"""
TCAA Order Browser Automation (Refactored)

Uses etere_client.py for ALL Etere interactions.
This file contains ONLY:
- PDF parsing orchestration
- Business logic (ROS definitions, bonus line prompting)
- Data transformation
- Calls to etere_client methods

NO Etere browser code lives here - it's all in etere_client.py.
"""

import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

# Add src to path for imports
_src_path = Path(__file__).parent.parent
if str(_src_path) not in sys.path:
    sys.path.insert(0, str(_src_path))

from parsers.tcaa_parser import (
    TCAAEstimate,
    format_time_for_description,
    parse_tcaa_pdf,
)

from browser_automation.etere_client import EtereClient
from browser_automation.language_utils import (
    extract_language_from_program,
    get_language_block_prefixes,
)
from browser_automation.ros_definitions import ROS_SCHEDULES

# ============================================================================
# DOMAIN MODELS (User Input)
# ============================================================================

@dataclass(frozen=True)
class BonusLineInput:
    """User input for a bonus line."""
    days: str
    time: str
    language: str
    hindi_punjabi_both: Optional[str] = None  # For South Asian disambiguation


# ============================================================================
# ROS (Run of Schedule) DEFINITIONS - Now using universal definitions
# ============================================================================

# Import universal ROS schedules (shared across all agencies)
# Defined in browser_automation/ros_definitions.py
# ROS_SCHEDULES already imported above

# Alias for backward compatibility with existing code
ROS_OPTIONS = ROS_SCHEDULES


# ============================================================================
# LANGUAGE BLOCK MAPPING - Now using universal utilities
# ============================================================================

# Import universal language utilities (shared across all agencies)
# Defined in browser_automation/language_utils.py


# ============================================================================
# PRESENTATION LAYER - User Input Gathering
# ============================================================================

def prompt_for_bonus_lines(estimate: TCAAEstimate) -> dict[int, BonusLineInput]:
    """
    Prompt user for bonus line specifications AND South Asian disambiguation (upfront, before automation).
    
    This gathers ALL user input needed for the entire estimate before any browser automation begins,
    enabling fully unattended processing.
    
    Args:
        estimate: TCAAEstimate object
    
    Returns:
        Dictionary mapping line index to BonusLineInput (for bonus lines and South Asian paid lines)
    """
    bonus_inputs = {}
    
    # Find bonus lines
    bonus_lines = [(idx, line) for idx, line in enumerate(estimate.lines) if line.is_bonus()]
    
    # Find South Asian paid lines (need disambiguation too!)
    south_asian_paid_lines = [
        (idx, line) for idx, line in enumerate(estimate.lines)
        if not line.is_bonus() and "South Asian" in extract_language_from_program(line.program)
    ]
    
    if not bonus_lines and not south_asian_paid_lines:
        return bonus_inputs
    
    print(f"\nEstimate {estimate.estimate_number} requires upfront input")
    print(f"  - {len(bonus_lines)} bonus line(s)")
    print(f"  - {len(south_asian_paid_lines)} South Asian paid line(s) (need block selection)")
    print("\nPlease specify how to enter each:\n")
    
    for line_idx, line in bonus_lines:
        print(f"Bonus Line {line_idx + 1}:")
        print(f"  Program: {line.program}")
        print(f"  Spots: {line.total_spots}")
        print()
        
        # Show ROS options
        print("  ROS (Run of Schedule) Options:")
        for idx, (name, definition) in enumerate(ROS_OPTIONS.items(), 1):
            print(f"    {idx}. {name} ROS - {definition['days']} {definition['time']}")
        print(f"    {len(ROS_OPTIONS) + 1}. Custom Entry")
        print()
        
        # A bonus row that names its language ("Chinese ROS", 2027 layout) offers that
        # language's ROS as the default; a row that names none (2026 "AV") has no default.
        default_choice = ros_default_choice(line.program)
        hint = f" [{default_choice} = {list(ROS_OPTIONS)[default_choice - 1]} ROS]" if default_choice else ""

        # Get choice
        while True:
            choice = input(f"  Select option (1-{len(ROS_OPTIONS) + 1}){hint}: ").strip()
            if not choice and default_choice:
                choice = str(default_choice)
            try:
                choice_num = int(choice)
                if 1 <= choice_num <= len(ROS_OPTIONS) + 1:
                    break
            except ValueError:
                pass
            print("  Invalid choice, try again")
        
        # Handle choice
        if choice_num <= len(ROS_OPTIONS):
            # ROS option selected
            ros_name = list(ROS_OPTIONS.keys())[choice_num - 1]
            ros_def = ROS_OPTIONS[ros_name]
            
            days = ros_def['days']
            time = ros_def['time']
            language = ros_def['language']
            
            # Handle South Asian disambiguation
            hindi_punjabi_both = None
            if language == "South Asian":
                print("\n  South Asian block selection:")
                print("    1. Hindi (SA blocks only)")
                print("    2. Punjabi (P blocks only)")
                print("    3. Both (SA and P blocks)")
                sa_choice = input("  Select (1-3): ").strip()
                
                if sa_choice == "1":
                    hindi_punjabi_both = "Hindi"
                elif sa_choice == "2":
                    hindi_punjabi_both = "Punjabi"
                else:
                    hindi_punjabi_both = "Both"
            
            print(f"  ✓ Selected: {ros_name} ROS")
            
        else:
            # Custom entry
            print("\n  Custom Entry:")
            days = input("    Days (e.g., M-F, M-Su, Sa-Su): ").strip()
            time = input("    Time (e.g., 8a-10a, 7p-11p): ").strip()
            language = input("    Language (e.g., Korean, Filipino): ").strip()
            
            # Handle South Asian
            hindi_punjabi_both = None
            if language.lower() == "south asian":
                print("    South Asian block selection:")
                print("      1. Hindi (SA blocks only)")
                print("      2. Punjabi (P blocks only)")
                print("      3. Both (SA and P blocks)")
                sa_choice = input("    Select (1-3): ").strip()
                
                if sa_choice == "1":
                    hindi_punjabi_both = "Hindi"
                elif sa_choice == "2":
                    hindi_punjabi_both = "Punjabi"
                else:
                    hindi_punjabi_both = "Both"
            
            print(f"  ✓ Custom: {days} {time} {language}")
        
        # Store input
        bonus_inputs[line_idx] = BonusLineInput(
            days=days,
            time=time,
            language=language,
            hindi_punjabi_both=hindi_punjabi_both
        )
        print()
    
    # Now gather South Asian paid line block selections
    if south_asian_paid_lines:
        print(f"\n{'='*70}")
        print("SOUTH ASIAN PAID LINES - Block Selection")
        print(f"{'='*70}\n")
        
        for line_idx, line in south_asian_paid_lines:
            print(f"South Asian Paid Line {line_idx + 1}:")
            print(f"  Program: {line.program}")
            print(f"  Days: {line.days}, Time: {line.time}")
            print(f"  Spots: {line.total_spots}")
            print()
            print("  Select programming blocks:")
            print("    1. Hindi (SA blocks only)")
            print("    2. Punjabi (P blocks only)")
            print("    3. Both (SA and P blocks)")
            
            while True:
                choice = input("  Select (1-3): ").strip()
                if choice in ["1", "2", "3"]:
                    break
                print("  Invalid choice, try again")
            
            if choice == "1":
                hindi_punjabi_both = "Hindi"
            elif choice == "2":
                hindi_punjabi_both = "Punjabi"
            else:
                hindi_punjabi_both = "Both"
            
            # Store as BonusLineInput (reusing the structure for paid South Asian)
            # days/time/language will be extracted from line data later
            bonus_inputs[line_idx] = BonusLineInput(
                days="",  # Not used for paid lines
                time="",  # Not used for paid lines
                language="South Asian",
                hindi_punjabi_both=hindi_punjabi_both
            )
            print(f"  ✓ Selected: {hindi_punjabi_both}")
            print()
    
    return bonus_inputs


def prompt_for_south_asian_disambiguation(description: str) -> str:
    """
    Prompt user to choose Hindi/Punjabi/Both for South Asian paid lines.
    
    Args:
        description: Line description for context
    
    Returns:
        "Hindi", "Punjabi", or "Both"
    """
    print(f"\nSouth Asian line: {description}")
    print("  Select programming blocks:")
    print("    1. Hindi (SA blocks only)")
    print("    2. Punjabi (P blocks only)")
    print("    3. Both (SA and P blocks)")
    
    while True:
        choice = input("  Select (1-3): ").strip()
        if choice == "1":
            return "Hindi"
        elif choice == "2":
            return "Punjabi"
        elif choice == "3":
            return "Both"
        else:
            print("  Invalid choice, try again")


# ============================================================================
# DIRECT DB ENTRY
# ============================================================================

def _create_tcaa_contract_direct(
    estimate: TCAAEstimate,
    bonus_inputs: dict,
    separation_intervals,
    order_code: Optional[str] = None,
    description: Optional[str] = None,
) -> Optional[int]:
    """Enter one TCAA estimate directly via DB (no browser).
    Returns contract_id on success, None on failure.
    """
    from browser_automation.etere_direct_client import EtereDirectClient, connect

    def _parse_date(s):
        for fmt in ('%m/%d/%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"Cannot parse date: {s!r}")

    def _secs_to_duration(seconds):
        return f":{seconds:02d}"

    conn = None
    try:
        conn = connect()
        client = EtereDirectClient(conn, owner="Charmaine Lane", autocommit=False)
        client.set_master_market("NYC")

        contract_code        = order_code or f"TCAA Toyota {estimate.estimate_number}"
        contract_description = description or f"Toyota SEA Est {estimate.estimate_number}"
        notes_line1          = estimate.description if hasattr(estimate, 'description') else "Asian Cable"
        notes_cpe            = f"{notes_line1}\nCPE WWDTA/Asian/{estimate.estimate_number}"

        contract_id = client.create_contract_header(
            code=contract_code,
            description=contract_description,
            customer_id=75,
            contract_date=_parse_date(estimate.flight_start),
            contract_end_date=_parse_date(estimate.flight_end),
            billing_type="agency",
            note=notes_cpe,
            # Customer Order Ref = the estimate number (the 2026 shape, '9706'; Lee 12/10/2026)
            customer_order_ref=str(estimate.estimate_number),
            allow_rename=True,
        )
        print(f"[TCAA DIRECT] ✓ Contract ID={contract_id} ({contract_code})")

        line_count = 0

        for line_idx, line in enumerate(estimate.lines):
            if line.is_bonus():
                bonus_input = bonus_inputs.get(line_idx)
                if not bonus_input:
                    print(f"  WARNING: No input for bonus line {line_idx + 1}, skipping")
                    continue
                days         = bonus_input.days
                time         = bonus_input.time
                language     = bonus_input.language
                booking_code = 10
                is_ros       = any(
                    d['days'] == days and d['time'] == time and d['language'] == language
                    for d in ROS_OPTIONS.values()
                )
                desc = f"BNS {language} ROS" if is_ros else f"BNS {days} {time} {language}"
            else:
                days         = line.days
                time         = line.time
                language     = extract_language_from_program(line.program)
                booking_code = 2
                desc         = f"{days} {format_time_for_description(time)} {language}"

            ranges = line_ranges(line, estimate)

            time_from, time_to = EtereClient.parse_time_range(time)
            time_range         = f"{time_from}-{time_to}"
            adjusted_days, _   = EtereClient.check_sunday_6_7a_rule(days, time)

            print(f"\n  Line {line_idx + 1}: {desc} → {len(ranges)} Etere line(s)")

            for rng in ranges:
                line_count += 1
                spw = rng['spots_per_week']
                if isinstance(spw, list):
                    spw = spw[0]
                total_spots = spw * rng['weeks']
                print(f"    [{line_count}] {rng['start_date']}–{rng['end_date']} spw={spw} total={total_spots}")

                line_id = client.add_contract_line(
                    market="SEA",
                    days=adjusted_days,
                    time_range=time_range,
                    description=desc,
                    rate=float(line.rate),
                    total_spots=total_spots,
                    spots_per_week=spw,
                    date_from=_parse_date(rng['start_date']),
                    date_to=_parse_date(rng['end_date']),
                    duration=_secs_to_duration(line.duration),
                    is_bonus=line.is_bonus(),
                    booking_code=booking_code,
                    separation_intervals=separation_intervals,
                    contract_id=contract_id,
                )
                # Only the line's own language stays: a Chinese line keeps M and C
                # blocks, not the Hmong show in the same window (Lee 12/10/2026).
                removed = client.keep_blocks_with_prefixes(
                    line_id, block_prefixes_for(language, bonus_inputs.get(line_idx))
                )
                if removed:
                    print(f"        {removed} block(s) of other languages removed")

        conn.commit()
        conn.close()
        print(f"\n[TCAA DIRECT] ✓ {line_count} lines committed")
        return contract_id

    except Exception as exc:
        print(f"[TCAA DIRECT] ✗ {exc}")
        import traceback
        traceback.print_exc()
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        return None


# ============================================================================
# MAIN PROCESSING FUNCTIONS
# ============================================================================

def block_prefixes_for(language: str, line_input=None) -> list:
    """Block name prefixes a line of `language` keeps. For South Asian the answer to the
    Hindi / Punjabi / Both question decides (SA, P, or both)."""
    return get_language_block_prefixes(language, getattr(line_input, "hindi_punjabi_both", None))


def line_ranges(line, estimate) -> list:
    """Date ranges for one line, from the grid's own WEEK COLUMNS. The flight dates are
    boundaries only: a 9/28-10/25 flight with columns 10/5, 10/12, 10/19 is three weeks
    from 10/5 (Lee 12/10/2026; weeks counted from the flight start booked it from 9/28)."""
    if not estimate.week_start_dates:
        raise ValueError(
            f"estimate {estimate.estimate_number}: no week column dates; the lines are not dated"
        )
    return EtereClient.consolidate_weeks(
        line.weekly_spots, estimate.week_start_dates, estimate.flight_end
    )


def ros_default_choice(program: str) -> Optional[int]:
    """1-based ROS menu number for a bonus row whose program names a language, else None."""
    if not program or "ROS" not in program.upper().split():
        return None
    language = extract_language_from_program(program)
    names = list(ROS_OPTIONS)
    return names.index(language) + 1 if language in names else None


def empty_estimates(estimates) -> list:
    """Estimate numbers that parsed with no lines."""
    return [est.estimate_number for est in estimates if not getattr(est, "lines", None)]


def names_for_estimate(estimate_number, gathered: dict, order_code=None, description=None):
    """(code, description) for ONE estimate. The gather asks for a code PREFIX and a
    description shared by every estimate; each contract carries its own estimate number
    (`TCAA Toyota 9716` / `Toyota SEA Est 9716`). Without gathered answers the caller's
    values are used as given."""
    prefix = (gathered or {}).get("order_code_prefix")
    if not prefix:
        return order_code, description
    code = f"{prefix} {estimate_number}"
    shared = (gathered.get("description") or "").strip()
    if not shared:
        return code, None
    if str(estimate_number) in shared:
        return code, shared
    return code, f"{shared} Est {estimate_number}"


def gather_tcaa_inputs(pdf_path: str) -> Optional[dict]:
    """Collect TCAA inputs upfront: show all estimates and ask which to process."""
    try:
        all_estimates = parse_tcaa_pdf(pdf_path)
    except Exception as e:
        print(f"[TCAA] ✗ Failed to parse PDF: {e}")
        return None

    print(f"\n{'='*70}")
    print("TCAA — UPFRONT INPUT COLLECTION")
    print(f"{'='*70}\n")
    print(f"  PDF contains {len(all_estimates)} estimate(s):\n")

    for i, est in enumerate(all_estimates, 1):
        line_count = len(est.lines) if hasattr(est, 'lines') else '?'
        print(f"  [{i}] Est {est.estimate_number}  |  "
              f"{est.flight_start} – {est.flight_end}  |  "
              f"{line_count} line(s)")

    print()
    raw = input("  Enter estimates to process (e.g. '1 3' or 'all') [all]: ").strip()

    if not raw or raw.lower() == 'all':
        selected = [est.estimate_number for est in all_estimates]
    else:
        chosen = []
        for token in raw.replace(',', ' ').split():
            try:
                idx = int(token) - 1
                if 0 <= idx < len(all_estimates):
                    chosen.append(all_estimates[idx].estimate_number)
            except ValueError:
                pass
        selected = chosen if chosen else [est.estimate_number for est in all_estimates]

    print(f"\n  ✓ Will process: {', '.join(selected)}")

    empty = empty_estimates([est for est in all_estimates if est.estimate_number in selected])
    if empty:
        print(f"\n  ✗ No lines were read for estimate(s) {', '.join(empty)}. The order is not "
              f"entered: a contract with no lines is never right. The parser needs a fix "
              f"for this layout.")
        return None

    # Contract code prefix — estimate number appended per contract
    default_prefix = "TCAA Toyota"
    raw_prefix = input(f"\n  Contract code prefix [{default_prefix}]: ").strip()
    code_prefix = raw_prefix or default_prefix

    default_desc = "Toyota SEA"
    raw_desc = input(f"  Description [{default_desc}]: ").strip()
    description = raw_desc or default_desc

    return {
        'selected_estimates': selected,
        'order_code_prefix':  code_prefix,
        'description':        description,
        'separation':         (10, 0, 0),
    }


def process_tcaa_order(
    pdf_path: str,
    estimate_number: Optional[str] = None,
    order_code: Optional[str] = None,
    description: Optional[str] = None,
    pre_gathered_inputs: Optional[dict] = None,
) -> bool:
    """
    Process TCAA order PDF - create contracts in Etere via direct DB.

    pre_gathered_inputs (the dict gather_tcaa_inputs returned, after the orchestrator's
    separation confirm) answers everything the gather already asked: which estimates,
    the code prefix, the description and the separation. With it this function makes ONE
    pass over the selected estimates and asks none of those questions again.

    Args:
        pdf_path: Path to the TCAA PDF
        estimate_number: Optional - process only this estimate
        order_code: Optional pre-gathered custom contract code
        description: Optional pre-gathered custom description

    Returns:
        True if all contracts created successfully
    """
    print(f"\n{'='*70}")
    print(f"PROCESSING TCAA ORDER: {pdf_path}")
    print(f"{'='*70}\n")
    
    # Parse PDF
    print("Parsing PDF...")
    all_estimates = parse_tcaa_pdf(pdf_path)
    
    # Detect separation intervals from PDF

    import pdfplumber
    
    detected_separation = None
    try:
        with pdfplumber.open(pdf_path) as pdf:
            full_text = ""
            for page in pdf.pages:
                full_text += page.extract_text() or ""
            
            # Try to detect separation from text
            from separation_utils import detect_separation_from_text
            detected_separation = detect_separation_from_text(full_text)
    except Exception as e:
        print(f"Warning: Could not detect separation from PDF: {e}")
    
    gathered = pre_gathered_inputs or {}
    selected = [str(n) for n in (gathered.get("selected_estimates") or [])]

    # Filter to the gathered selection, else to the one estimate named
    if selected:
        by_number = {est.estimate_number: est for est in all_estimates}
        missing = [n for n in selected if n not in by_number]
        if missing:
            print(f"✗ Estimate(s) {', '.join(missing)} not found in PDF")
            return False
        estimates = [by_number[n] for n in selected]
        print(f"✓ Will process {len(estimates)} estimate(s): {', '.join(selected)}\n")
    elif estimate_number:
        estimates = [est for est in all_estimates if est.estimate_number == estimate_number]
        if not estimates:
            print(f"✗ Estimate {estimate_number} not found in PDF")
            return False
        
        # Check if there are other estimates we could batch process
        if len(all_estimates) > 1:
            print(f"{'='*70}")
            print("BATCH PROCESSING OPPORTUNITY")
            print(f"{'='*70}")
            print(f"You selected estimate {estimate_number}, but this PDF contains {len(all_estimates)} total estimates:")
            for est in all_estimates:
                marker = " ← SELECTED" if est.estimate_number == estimate_number else ""
                print(f"  - Estimate {est.estimate_number}{marker}")
            print()
            print("Would you like to process ALL estimates together?")
            print("Benefits:")
            print("  ✓ Same bonus line setup applies to all")
            print("  ✓ Same separation applies to all")
            print("  ✓ Fully unattended after initial setup")
            print("  ✓ Saves time on repetitive inputs")
            print()
            
            batch_all = input("Process all estimates together? (Y/n): ").strip().lower()
            
            if batch_all in ['', 'y', 'yes']:
                print(f"\n✓ Will process all {len(all_estimates)} estimates in batch mode\n")
                estimates = all_estimates  # Process all!
            else:
                print(f"\n✓ Will process only estimate {estimate_number}\n")
        else:
            print(f"Processing estimate {estimate_number} (only estimate in PDF)\n")
    else:
        # No estimate_number specified - this means user selected multiple from CLI
        # Check if they want just the selected ones or all in the PDF
        estimates = all_estimates
        
        print(f"{'='*70}")
        print("ESTIMATE SELECTION")
        print(f"{'='*70}")
        print(f"Found {len(estimates)} total estimates in this PDF:")
        for idx, est in enumerate(estimates, 1):
            print(f"  {idx}. Estimate {est.estimate_number}")
        print()
        print(f"Process ALL {len(estimates)} estimates together?")
        print("  ✓ Same bonus line setup applies to all")
        print("  ✓ Same separation applies to all")
        print("  ✓ Fully unattended after initial setup")
        print()
        
        batch_all = input(f"Process all {len(estimates)} estimates? (Y/n): ").strip().lower()
        
        if batch_all not in ['', 'y', 'yes']:
            # User wants to select specific ones
            print("\nWhich estimates do you want to process?")
            print("Options:")
            print("  - Enter numbers separated by commas (e.g., 1,2,4)")
            print("  - Enter ranges (e.g., 1-3,5)")
            print("  - Enter 'all' to process all")
            print("  - Press Enter to cancel")
            
            selection = input("\nYour selection: ").strip().lower()
            
            if not selection:
                print("\n✗ Processing cancelled")
                return False
            
            if selection == 'all':
                print(f"\n✓ Will process all {len(estimates)} estimates\n")
            else:
                # Parse selection (handles "1,2,4" or "1-3,5")
                selected_indices = set()
                try:
                    for part in selection.split(','):
                        part = part.strip()
                        if '-' in part:
                            # Range like "1-3"
                            start, end = part.split('-')
                            selected_indices.update(range(int(start), int(end) + 1))
                        else:
                            # Single number
                            selected_indices.add(int(part))
                    
                    # Convert to 0-indexed and filter valid estimates
                    selected_indices = [i - 1 for i in sorted(selected_indices) if 1 <= i <= len(estimates)]
                    estimates = [estimates[i] for i in selected_indices]
                    
                    if not estimates:
                        print("\n✗ No valid estimates selected")
                        return False
                    
                    print(f"\n✓ Will process {len(estimates)} estimate(s): {', '.join(est.estimate_number for est in estimates)}\n")
                    
                except (ValueError, IndexError) as e:
                    print(f"\n✗ Invalid selection: {e}")
                    return False
        else:
            print(f"\n✓ Will process all {len(estimates)} estimates in batch mode\n")
    
    empty = empty_estimates(estimates)
    if empty:
        print(f"✗ No lines were read for estimate(s) {', '.join(empty)}. "
              f"A contract with no lines is never entered; nothing was written.")
        return False

    # Gather bonus line inputs upfront
    print(f"{'='*70}")
    print("ANALYZING ESTIMATES FOR BATCH PROCESSING")
    print(f"{'='*70}\n")
    
    # Check if all estimates have identical bonus line structure
    all_bonus_inputs = {}
    
    if len(estimates) > 1:
        # Analyze bonus line patterns across all estimates
        bonus_patterns = []
        for estimate in estimates:
            bonus_lines = [(idx, line) for idx, line in enumerate(estimate.lines) if line.is_bonus()]
            south_asian_paid = [(idx, line) for idx, line in enumerate(estimate.lines) 
                               if not line.is_bonus() and "South Asian" in extract_language_from_program(line.program)]
            bonus_patterns.append((len(bonus_lines), len(south_asian_paid)))
        
        # Check if all patterns are identical
        if len(set(bonus_patterns)) == 1:
            print(f"✓ All {len(estimates)} estimates have identical structure:")
            print(f"  - {bonus_patterns[0][0]} bonus line(s) each")
            print(f"  - {bonus_patterns[0][1]} South Asian paid line(s) each")
            print()
            
            # Offer batch mode
            print("Bonus Line Configuration:")
            print("  1. Apply same setup to ALL estimates (recommended)")
            print("  2. Configure each estimate individually")
            
            if bonus_patterns[0] == (0, 0):
                batch_bonus = "1"  # nothing to configure; do not ask
            else:
                batch_bonus = input("\nSelect option (1-2) [default: 1]: ").strip() or "1"
            
            if batch_bonus == "1":
                # Configure once, apply to all
                print(f"\n{'='*70}")
                print("CONFIGURE BONUS LINES (will apply to all estimates)")
                print(f"{'='*70}\n")
                
                template_inputs = prompt_for_bonus_lines(estimates[0])
                
                # Apply to all estimates
                for estimate in estimates:
                    all_bonus_inputs[estimate.estimate_number] = template_inputs
                
                print(f"\n✓ Configuration will be applied to all {len(estimates)} estimates")
            else:
                # Individual configuration
                print(f"\n{'='*70}")
                print("GATHERING BONUS LINE INPUTS (individual mode)")
                print(f"{'='*70}\n")
                
                for estimate in estimates:
                    bonus_inputs = prompt_for_bonus_lines(estimate)
                    all_bonus_inputs[estimate.estimate_number] = bonus_inputs
        else:
            # Different structures, must configure individually
            print("✗ Estimates have different structures - individual configuration required")
            print()
            print(f"{'='*70}")
            print("GATHERING BONUS LINE INPUTS")
            print(f"{'='*70}\n")
            
            for estimate in estimates:
                bonus_inputs = prompt_for_bonus_lines(estimate)
                all_bonus_inputs[estimate.estimate_number] = bonus_inputs
    else:
        # Single estimate
        print(f"{'='*70}")
        print("GATHERING BONUS LINE INPUTS")
        print(f"{'='*70}\n")
        
        for estimate in estimates:
            bonus_inputs = prompt_for_bonus_lines(estimate)
            all_bonus_inputs[estimate.estimate_number] = bonus_inputs
    
    # Confirm separation intervals upfront (before browser automation)
    print(f"\n{'='*70}")
    print("CONFIRMING SEPARATION INTERVALS")
    print(f"{'='*70}\n")
    
    from separation_utils import confirm_separation_intervals
    
    # Check if we should offer batch mode for separation
    if gathered.get("separation") is not None:
        separation_intervals = tuple(gathered["separation"])
        print(f"✓ Separation from the gather: {separation_intervals} (the PDF states "
              f"{detected_separation if detected_separation is not None else 'none'})")
    elif len(estimates) > 1:
        print(f"Found {len(estimates)} estimates in this order")
        
        if detected_separation is not None:
            print(f"✓ PDF specifies separation: {detected_separation} minutes")
        else:
            print("No separation specified in PDF (will use default 15 minutes)")
        
        print()
        print("Separation Configuration:")
        print("  1. Apply same separation to ALL estimates (recommended)")
        print("  2. Configure each estimate individually")
        
        batch_separation = input("\nSelect option (1-2) [default: 1]: ").strip() or "1"
        
        if batch_separation == "1":
            # Configure once, apply to all
            separation_intervals = confirm_separation_intervals(
                detected_separation=detected_separation,
                order_type="TCAA",
                estimate_number=f"All {len(estimates)} estimates"
            )
            
            print(f"\n✓ Separation {separation_intervals} will apply to all {len(estimates)} estimates")
        else:
            # This shouldn't really happen for TCAA but handle it anyway
            # We'll still use the same separation for simplicity
            separation_intervals = confirm_separation_intervals(
                detected_separation=detected_separation,
                order_type="TCAA",
                estimate_number=estimates[0].estimate_number if len(estimates) == 1 else None
            )
    else:
        # Single estimate - normal flow
        separation_intervals = confirm_separation_intervals(
            detected_separation=detected_separation,
            order_type="TCAA",
            estimate_number=estimates[0].estimate_number
        )
    
    print(f"\n✓ Separation intervals confirmed: {separation_intervals}")
    
    print(f"\n{'='*70}")
    print("STARTING CONTRACT CREATION")
    print(f"{'='*70}\n")

    success_count = 0
    for estimate in estimates:
        bonus_inputs = all_bonus_inputs[estimate.estimate_number]
        est_code, est_description = names_for_estimate(
            estimate.estimate_number, gathered, order_code, description
        )
        contract_id = _create_tcaa_contract_direct(
            estimate, bonus_inputs, separation_intervals, est_code, est_description
        )
        if contract_id:
            success_count += 1
            print(f"\n✓ Estimate {estimate.estimate_number} completed successfully")
        else:
            print(f"\n✗ Estimate {estimate.estimate_number} FAILED")
            cont = input("\nContinue with remaining contracts? (y/n): ").strip().lower()
            if cont != 'y':
                break
        print()
    print(f"\n{'='*70}")
    print("TCAA ORDER PROCESSING COMPLETE")
    print(f"{'='*70}")
    print(f"Successfully created: {success_count}/{len(estimates)} contracts")
    return success_count == len(estimates)


