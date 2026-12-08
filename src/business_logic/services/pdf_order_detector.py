"""
PDF Detection Adapter - Bridges file I/O with detection service.

This adapter handles PDF file reading and delegates detection logic
to the OrderDetectionService. This separation allows easy testing
and keeps file I/O concerns separate from business logic.
"""

import sys
from pathlib import Path

import pdfplumber

# Add src to path for imports
_src_path = Path(__file__).parent.parent.parent
if str(_src_path) not in sys.path:
    sys.path.insert(0, str(_src_path))

from business_logic.services.order_detection_service import OrderDetectionService
from domain.enums import OrderType


def _second_page_text(pdf: pdfplumber.PDF) -> str | None:
    """Text of the page the agency rules read as "page 2".

    An agency-system IO can put pages of terms between the cover and the
    schedule (Crispin order 216085 rev 2: schedule on page 5). When a later
    page opens with "Brand Time Schedule", that page is the one to read;
    otherwise this is page 2 as before.
    """
    if len(pdf.pages) < 2:
        return None
    second = pdf.pages[1].extract_text()
    if "Brand Time Schedule" in (second or ""):
        return second
    for page in pdf.pages[2:]:
        text = page.extract_text() or ""
        if text.lstrip().startswith("Brand Time Schedule"):
            return text
    return second


class PDFOrderDetector:
    """
    Adapter that reads PDFs and uses OrderDetectionService for detection.

    This class handles the file I/O layer, keeping it separate from
    the pure business logic in OrderDetectionService.
    """

    def __init__(self, detection_service: OrderDetectionService | None = None):
        """
        Initialize detector with optional service dependency injection.

        Args:
            detection_service: Optional detection service instance.
                             If None, creates a new one.
        """
        self._service = detection_service or OrderDetectionService()

    def _ocr_first_page(self, pdf_path: Path, dpi: int = 200) -> str:
        """
        Render the first page via PyMuPDF + tesseract OCR.

        Used as a fallback when pdfplumber returns insufficient text
        (image-based PDFs with vector-outline fonts).  Returns "" if
        OCR dependencies are not installed.
        """
        try:
            import fitz
            import pytesseract
            from PIL import Image
        except ImportError:
            return ""
        try:
            import os as _os
            import sys as _sys

            if _sys.platform == "win32":
                default = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
                if _os.path.exists(default):
                    pytesseract.pytesseract.tesseract_cmd = default
            doc = fitz.open(str(pdf_path))
            page = doc[0]
            mat = fitz.Matrix(dpi / 72, dpi / 72)
            pix = page.get_pixmap(matrix=mat, colorspace=fitz.csGRAY)
            img = Image.frombytes("L", [pix.width, pix.height], pix.samples)
            text = pytesseract.image_to_string(img, config="--psm 6")
            doc.close()
            return text
        except Exception:
            return ""

    def detect_order_type(self, pdf_path: Path | str, silent: bool = False) -> OrderType:
        """
        Detect order type from PDF file.

        Detection order:
        1. Try known agency detection via pdfplumber text
        2. If < 50 chars extracted, retry with OCR (image-based PDFs)
        3. If UNKNOWN, check for Charmaine-style template
        4. If still UNKNOWN and encoding issues, prompt for H&L Partners

        Args:
            pdf_path: Path to PDF file
            silent: If True, suppress interactive prompts

        Returns:
            OrderType enum value
        """
        pdf_path = Path(pdf_path)

        # H/L Buy Detail Report uses Type3 custom fonts — detect before pdfplumber
        # opens the file to avoid Windows file-lock conflicts with PyMuPDF.
        try:
            from browser_automation.parsers.hl_bdr_parser import is_bdr_pdf

            _bdr_result = is_bdr_pdf(str(pdf_path))
            print(f"[DETECT] BDR check: {_bdr_result} ({pdf_path.name})")
            if _bdr_result:
                return OrderType.HL_BDR
        except Exception as _e:
            print(f"[DETECT] BDR check error: {_e}")

        try:
            has_encoding = False
            with pdfplumber.open(pdf_path) as pdf:
                # Extract text from first page
                first_page_text = pdf.pages[0].extract_text() or ""

                # Extract text from second page if available
                second_page_text = None
                if len(pdf.pages) > 1:
                    second_page_text = _second_page_text(pdf)

                # Image-based PDF? Fall back to OCR before giving up
                if len(first_page_text.strip()) < 50:
                    ocr_text = self._ocr_first_page(pdf_path)
                    if len(ocr_text.strip()) >= 50:
                        first_page_text = ocr_text

                # Use service for detection of known agencies
                order_type = self._service.detect_from_text(first_page_text, second_page_text)

                # If no known agency detected, check for Charmaine template
                if order_type == OrderType.UNKNOWN:
                    if self._is_charmaine_template(first_page_text, pdf):
                        return OrderType.CHARMAINE

                has_encoding = self._service.has_encoding_issues(first_page_text)

            # pdfplumber is closed here — safe for PyMuPDF to open the same file
            # Auto-detect H/L Buy Detail Report (rotated PDF, custom Type3 font)
            if order_type == OrderType.UNKNOWN and has_encoding:
                try:
                    from browser_automation.parsers.hl_bdr_parser import is_bdr_pdf

                    if is_bdr_pdf(str(pdf_path)):
                        return OrderType.HL_BDR
                except Exception:
                    pass

            if order_type == OrderType.UNKNOWN and not silent and has_encoding:
                print(
                    "\n[DETECT] [!] WARNING: PDF has encoding issues - text cannot be read properly"
                )
                print(
                    "[DETECT] This PDF may need to be re-saved using Chrome's 'Print to PDF' feature"
                )
                print("[DETECT] If you know the agency, you can manually specify it below:")
                print("\nIs this an H&L Partners order? (y/n): ", end="")
                response = input().strip().lower()
                if response in ["y", "yes"]:
                    return OrderType.HL

            # Filename-based fallback for PDFs whose content doesn't carry agency markers
            if order_type == OrderType.UNKNOWN:
                from business_logic.services.order_detection_service import detect_from_filename

                order_type = detect_from_filename(pdf_path.name)

            return order_type

        except Exception as e:
            print(f"[DETECT] Error detecting order type: {e}")
            return OrderType.UNKNOWN

    def _is_charmaine_template(self, text: str, pdf: pdfplumber.PDF) -> bool:
        """
        Detect Charmaine's Excel-based template format.

        Key indicators (need 3 of 5):
        - "Crossings TV" in title (with colon, "Media Proposal", etc.)
        - "AIRTIME" or "Schedule" in header
        - "Advertiser" field present
        - "ROS Bonus" or "BONUS" in table rows
        - "Charmaine" in submitted by / AE email

        Args:
            text: First page text
            pdf: Open pdfplumber PDF object

        Returns:
            True if this matches Charmaine's template
        """
        text_lower = text.lower()

        # Marker 1: Crossings TV title (various formats, incl. no-space PDF artifact)
        has_crossings_title = (
            "crossings tv:" in text_lower
            or "crossings tv media proposal" in text_lower
            or "crossingstv" in text_lower
        )

        # Marker 2: Airtime/Schedule keywords
        has_airtime = "airtime" in text_lower or (
            "flight" in text_lower and "schedule" in text_lower
        )

        # Marker 3: Advertiser or Client field
        has_advertiser = "advertiser" in text_lower or any(
            line.strip().lower().startswith("client ") for line in text.split("\n")
        )

        # Marker 4: Bonus lines (ROS Bonus, or just BONUS with language)
        has_bonus = "ros bonus" in text_lower or "bonus" in text_lower

        # Marker 5: Charmaine's name (in submitted by or email)
        has_charmaine = "charmaine" in text_lower

        # Must have at least 3 of 5 markers
        markers = [has_crossings_title, has_airtime, has_advertiser, has_bonus, has_charmaine]
        if sum(markers) < 3:
            return False

        # Extra confidence: check for table with $ amounts
        try:
            tables = pdf.pages[0].extract_tables()
            if tables:
                for table in tables:
                    for row in table:
                        if row and any(cell and "$" in str(cell) for cell in row if cell):
                            return True
        except Exception:
            pass  # Table extraction is a heuristic; failure is non-fatal

        # If we had 3+ markers, still likely Charmaine even without table parse
        return sum(markers) >= 3

    def detect_multi_order_pdf(self, pdf_path: Path | str) -> tuple[OrderType, int]:
        """
        Detect if PDF contains multiple orders and return count.

        Args:
            pdf_path: Path to PDF file

        Returns:
            Tuple of (OrderType, count of orders)
        """
        pdf_path = Path(pdf_path)

        # H/L Buy Detail Report uses Type3 custom fonts — detect before pdfplumber
        try:
            from browser_automation.parsers.hl_bdr_parser import is_bdr_pdf

            if is_bdr_pdf(str(pdf_path)):
                return (OrderType.HL_BDR, 1)
        except Exception:
            pass

        try:
            with pdfplumber.open(pdf_path) as pdf:
                # Extract ALL text from ALL pages
                full_text = ""
                for page in pdf.pages:
                    full_text += page.extract_text() or ""

                # Detect order type
                first_page_text = pdf.pages[0].extract_text() or ""
                second_page_text = None
                if len(pdf.pages) > 1:
                    second_page_text = _second_page_text(pdf)

                # Image-based PDF? Fall back to OCR
                if len(first_page_text.strip()) < 50:
                    ocr_text = self._ocr_first_page(pdf_path)
                    if len(ocr_text.strip()) >= 50:
                        first_page_text = ocr_text
                        full_text = ocr_text

                order_type = self._service.detect_from_text(first_page_text, second_page_text)

                # If unknown, check Charmaine
                if order_type == OrderType.UNKNOWN:
                    if self._is_charmaine_template(first_page_text, pdf):
                        order_type = OrderType.CHARMAINE

                # Check for multiple orders
                if order_type == OrderType.TCAA:
                    count = self._service.count_tcaa_orders(full_text)
                    return (order_type, count)

                # Charmaine multi-page: each page with data = separate order
                if order_type == OrderType.CHARMAINE:
                    count = self._count_charmaine_orders(pdf)
                    return (order_type, count)

                # Filename fallback for PDFs with no agency text markers
                if order_type == OrderType.UNKNOWN:
                    from business_logic.services.order_detection_service import detect_from_filename

                    order_type = detect_from_filename(pdf_path.name)

                # All other types: assume single order
                return (order_type, 1)

        except Exception as e:
            print(f"[DETECT] Error detecting multi-order PDF: {e}")
            return (OrderType.UNKNOWN, 1)

    def _count_charmaine_orders(self, pdf: pdfplumber.PDF) -> int:
        """
        Count the number of orders in a Charmaine-style PDF.

        Each page with actual order data (language rows, $ amounts)
        counts as a separate order. Signature/audit pages are excluded.

        Args:
            pdf: Open pdfplumber PDF object

        Returns:
            Number of orders found
        """
        count = 0
        for page in pdf.pages:
            try:
                tables = page.extract_tables()
                if tables:
                    has_data = any(
                        row
                        for table in tables
                        for row in table
                        if row
                        and any(
                            cell and ("$" in str(cell) or "ROS" in str(cell))
                            for cell in row
                            if cell
                        )
                    )
                    if has_data:
                        count += 1
            except Exception:
                continue
        return max(count, 1)

    def split_multi_order_pdf(self, pdf_path: Path | str, order_type: OrderType) -> list[dict]:
        """
        Split a multi-order PDF into separate order data.

        Args:
            pdf_path: Path to PDF file
            order_type: Type of orders in the PDF

        Returns:
            List of dicts with order-specific data
        """
        pdf_path = Path(pdf_path)

        try:
            with pdfplumber.open(pdf_path) as pdf:
                # Extract ALL text
                full_text = ""
                for page in pdf.pages:
                    full_text += page.extract_text() or ""

                # Split based on order type
                if order_type == OrderType.TCAA:
                    return self._service.split_tcaa_orders(full_text)

                # Default: single order
                return [{"estimate": "Unknown", "text": full_text}]

        except Exception as e:
            print(f"[SPLIT] Error splitting multi-order PDF: {e}")
            return [{"estimate": "Unknown", "text": ""}]

    def extract_client_name(self, pdf_path: Path | str, order_type: OrderType) -> str | None:
        """
        Extract client/advertiser name from PDF.

        Args:
            pdf_path: Path to PDF file
            order_type: Detected order type

        Returns:
            Client name if found, None otherwise
        """
        pdf_path = Path(pdf_path)

        try:
            with pdfplumber.open(pdf_path) as pdf:
                first_page_text = pdf.pages[0].extract_text() or ""

                second_page_text = None
                if len(pdf.pages) > 1:
                    second_page_text = _second_page_text(pdf)

            # Image-only (scanned) PDF — extract_text() yields nothing, so the
            # text-based client-name patterns never match and the UI shows
            # "Unknown".
            if len(first_page_text.strip()) < 50:
                # WorldLink scans: Claude vision reads the advertiser cleanly
                # (OCR misreads it, e.g. "Feeding"->"Eeeding"). Cached in a
                # sidecar, so this shares the one call used for entry.
                if order_type == OrderType.WORLDLINK:
                    try:
                        from browser_automation.parsers.worldlink_parser import (
                            _vision_extract_worldlink,
                        )

                        od = _vision_extract_worldlink(pdf_path)
                        advertiser = (od or {}).get("advertiser", "")
                        if advertiser and advertiser != "Unknown":
                            return advertiser
                    except Exception:
                        pass  # fall back to OCR below
                # Otherwise OCR the first page for a rough display label.
                ocr_text = self._ocr_first_page(pdf_path)
                if len(ocr_text.strip()) >= 50:
                    first_page_text = ocr_text

            # Charmaine template: look for "Advertiser" field
            if order_type == OrderType.CHARMAINE:
                return self._extract_charmaine_client_name(first_page_text)

            return self._service.extract_client_name(first_page_text, second_page_text, order_type)

        except Exception as e:
            print(f"[EXTRACT] Error extracting client name: {e}")
            return None

    def _extract_charmaine_client_name(self, text: str) -> str | None:
        """
        Extract advertiser name from Charmaine-style PDF text.

        Looks for "Advertiser {name}" pattern in the header section.

        Args:
            text: First page text content

        Returns:
            Advertiser name or None
        """
        for line in text.split("\n"):
            line_stripped = line.strip()
            if line_stripped.startswith("Advertiser "):
                return line_stripped.replace("Advertiser ", "", 1).strip()
        return None

    def extract_customer_name(
        self, pdf_path: Path | str, order_type: OrderType | None = None
    ) -> str | None:
        """
        Extract customer/advertiser name from PDF (alias for extract_client_name).

        If order_type is not provided, detects it first.

        Args:
            pdf_path: Path to PDF file
            order_type: Optional detected order type (will detect if not provided)

        Returns:
            Customer name if found, None otherwise
        """
        if order_type is None:
            order_type = self.detect_order_type(pdf_path, silent=True)

        return self.extract_client_name(pdf_path, order_type)

    def extract_customer_name_from_text(self, text: str, order_type: OrderType) -> str | None:
        """
        Extract customer/advertiser name from text.

        Useful for multi-order PDFs where text has already been split.

        Args:
            text: Order text
            order_type: Type of order

        Returns:
            Customer name if found, None otherwise
        """
        # Charmaine template: look for "Advertiser" field in text
        if order_type == OrderType.CHARMAINE:
            return self._extract_charmaine_client_name(text)

        return self._service.extract_client_name(
            text,
            None,  # No second page text for split orders
            order_type,
        )
