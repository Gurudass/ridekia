from flask import (render_template, redirect, url_for, request,
                   flash, jsonify, abort)
from flask_login import login_required, current_user
from datetime import datetime, date
from ..models import Venue, ParkingZone, ParkingSlot, Booking
from ..extensions import db
from . import events


# ──────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────

def organizer_required(f):
    """Decorator: only organisers can access."""
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if current_user.role not in ("organizer", "admin"):
            flash("You need an organizer account to access this.", "error")
            return redirect(url_for("main.dashboard"))
        return f(*args, **kwargs)
    return wrapper


# ──────────────────────────────────────────────────────────────
# PUBLIC — Browse Venues
# ──────────────────────────────────────────────────────────────

@events.route("/park")
def browse():
    city  = request.args.get("city", "").strip()
    vtype = request.args.get("type", "").strip()

    # City alias map — "Bengaluru" modal sends "Bengaluru" but DB may store "Bangalore"
    CITY_ALIASES = {
        "bengaluru":  ["bengaluru", "bangalore"],
        "bangalore":  ["bangalore", "bengaluru"],
        "delhi":      ["delhi", "delhi-ncr", "new delhi"],
        "delhi-ncr":  ["delhi", "delhi-ncr", "new delhi"],
        "mumbai":     ["mumbai", "bombay"],
        "kolkata":    ["kolkata", "calcutta"],
        "chennai":    ["chennai", "madras"],
        "kochi":      ["kochi", "cochin"],
    }

    from sqlalchemy import or_
    query = Venue.query.filter_by(is_active=True)
    if city:
        variants = CITY_ALIASES.get(city.lower(), [city.lower()])
        city_filters = or_(*[Venue.city.ilike(f"%{v}%") for v in variants])
        query = query.filter(city_filters)
    if vtype:
        query = query.filter_by(venue_type=vtype)

    venues = query.order_by(Venue.event_date.asc()).all()
    cities = db.session.query(Venue.city).distinct().all()
    cities = [c[0] for c in cities if c[0]]
    return render_template("events/browse.html", venues=venues,
                           cities=cities, selected_city=city, selected_type=vtype)


@events.route("/park/venue/<int:venue_id>")
def venue_detail(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    now = datetime.utcnow()
    return render_template("events/venue_detail.html", venue=venue, now=now)


# ──────────────────────────────────────────────────────────────
# PUBLIC — Booking Flow
# ──────────────────────────────────────────────────────────────

@events.route("/park/book/<int:zone_id>", methods=["GET", "POST"])
@login_required
def book_slot(zone_id):
    zone = ParkingZone.query.get_or_404(zone_id)
    venue = zone.venue
    now = datetime.utcnow()

    # Find first available slot
    slot = ParkingSlot.query.filter_by(zone_id=zone_id, status="available").first()
    if not slot:
        flash("No slots available in this zone right now.", "error")
        return redirect(url_for("events.venue_detail", venue_id=venue.id))

    if request.method == "POST":
        vehicle_number = request.form.get("vehicle_number", "").strip().upper()
        booked_hours   = float(request.form.get("booked_hours", 2))
        booking_date_str = request.form.get("booking_date", "")
        payment_mode   = request.form.get("payment_mode", "cash")

        # Validation
        if not vehicle_number:
            flash("Vehicle number is required.", "error")
            return render_template("events/book_slot.html", zone=zone, venue=venue, slot=slot, now=now)

        try:
            booking_date = datetime.strptime(booking_date_str, "%Y-%m-%d").date()
        except ValueError:
            booking_date = date.today()

        # Lock the slot
        slot.status = "booked"
        zone.slots_available = max(0, zone.slots_available - 1)

        amount = round(booked_hours * zone.price_per_hour, 2)

        import uuid
        booking = Booking(
            user_id        = current_user.id,
            slot_id        = slot.id,
            venue_id       = venue.id,
            vehicle_number = vehicle_number,
            booking_date   = booking_date,
            booked_hours   = booked_hours,
            payment_mode   = payment_mode,
            payment_status = "paid" if payment_mode == "online" else "pending",
            amount_paid    = amount if payment_mode == "online" else 0.0,
            base_amount    = amount,
        )
        db.session.add(booking)
        db.session.commit()

        flash("Booking confirmed! Show your QR at the gate.", "success")
        return redirect(url_for("events.booking_detail", booking_id=booking.id))

    return render_template("events/book_slot.html", zone=zone, venue=venue, slot=slot, now=now)


@events.route("/park/booking/<int:booking_id>")
@login_required
def booking_detail(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if booking.user_id != current_user.id:
        abort(403)
    return render_template("events/booking_detail.html", booking=booking)


@events.route("/park/my-bookings")
@login_required
def my_bookings():
    bookings = (Booking.query
                .filter_by(user_id=current_user.id)
                .order_by(Booking.created_at.desc())
                .all())
    return render_template("events/my_bookings.html", bookings=bookings)


@events.route("/park/booking/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if booking.user_id != current_user.id:
        abort(403)
    if booking.status in ("entered", "exited"):
        flash("Cannot cancel a booking that is already active/completed.", "error")
    else:
        booking.status = "cancelled"
        booking.slot.status = "available"
        booking.slot.zone.slots_available += 1
        db.session.commit()
        flash("Booking cancelled successfully.", "success")
    return redirect(url_for("events.my_bookings"))


# ──────────────────────────────────────────────────────────────
# ORGANIZER — Dashboard & Venue Management
# ──────────────────────────────────────────────────────────────

@events.route("/organizer")
@organizer_required
def organizer_dashboard():
    venues = Venue.query.filter_by(organizer_id=current_user.id).order_by(Venue.created_at.desc()).all()
    return render_template("events/organizer_dashboard.html", venues=venues)


@events.route("/organizer/venue/new", methods=["GET", "POST"])
@organizer_required
def create_venue():
    if request.method == "POST":
        name       = request.form.get("name", "").strip()
        venue_type = request.form.get("venue_type", "event")
        address    = request.form.get("address", "").strip()
        city       = request.form.get("city", "").strip()
        description= request.form.get("description", "").strip()
        event_name = request.form.get("event_name", "").strip()
        event_date_str = request.form.get("event_date", "")

        if not name or not city:
            flash("Venue name and city are required.", "error")
            return render_template("events/create_venue.html")

        event_date = None
        if event_date_str:
            try:
                event_date = datetime.strptime(event_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass

        venue = Venue(
            organizer_id=current_user.id,
            name=name, venue_type=venue_type,
            address=address, city=city,
            description=description,
            event_name=event_name, event_date=event_date,
        )
        db.session.add(venue)
        db.session.commit()
        flash(f"Venue '{name}' created! Now add parking zones.", "success")
        return redirect(url_for("events.manage_zones", venue_id=venue.id))

    return render_template("events/create_venue.html")


@events.route("/organizer/venue/<int:venue_id>/zones", methods=["GET", "POST"])
@organizer_required
def manage_zones(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    if venue.organizer_id != current_user.id:
        abort(403)

    if request.method == "POST":
        zone_name    = request.form.get("zone_name", "").strip()
        floor        = request.form.get("floor", "G").strip()
        vehicle_type = request.form.get("vehicle_type", "car")
        total_slots  = int(request.form.get("total_slots", 50))
        price        = float(request.form.get("price_per_hour", 30))

        if not zone_name:
            flash("Zone name is required.", "error")
        else:
            zone = ParkingZone(
                venue_id=venue.id,
                name=zone_name, floor=floor,
                vehicle_type=vehicle_type,
                total_slots=total_slots,
                slots_available=total_slots,
                price_per_hour=price,
            )
            db.session.add(zone)
            db.session.flush()  # get zone.id

            # Auto-generate individual slot rows
            prefix = zone_name[:1].upper()
            for i in range(1, total_slots + 1):
                slot = ParkingSlot(
                    zone_id=zone.id,
                    slot_number=f"{prefix}-{i:02d}",
                    status="available"
                )
                db.session.add(slot)

            db.session.commit()
            flash(f"Zone '{zone_name}' with {total_slots} slots created!", "success")

    return render_template("events/manage_zones.html", venue=venue)


@events.route("/organizer/venue/<int:venue_id>/live")
@organizer_required
def live_dashboard(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    if venue.organizer_id != current_user.id:
        abort(403)

    active_bookings   = Booking.query.filter_by(venue_id=venue_id, status="entered").all()
    confirmed_bookings= Booking.query.filter_by(venue_id=venue_id, status="confirmed").all()
    exited_bookings   = Booking.query.filter_by(venue_id=venue_id, status="exited").all()

    # Overstay: entered but past their booked_hours
    now = datetime.utcnow()
    overstay = []
    for b in active_bookings:
        if b.entry_time:
            hrs_inside = (now - b.entry_time).total_seconds() / 3600
            if hrs_inside > b.booked_hours:
                overstay.append(b)

    return render_template("events/live_dashboard.html",
                           venue=venue,
                           active_bookings=active_bookings,
                           confirmed_bookings=confirmed_bookings,
                           exited_bookings=exited_bookings,
                           overstay=overstay,
                           now=now)


@events.route("/organizer/venue/<int:venue_id>/toggle", methods=["POST"])
@organizer_required
def toggle_venue(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    if venue.organizer_id != current_user.id:
        abort(403)
    venue.is_active = not venue.is_active
    db.session.commit()
    status = "activated" if venue.is_active else "deactivated"
    flash(f"Venue {status}.", "success")
    return redirect(url_for("events.organizer_dashboard"))


# ──────────────────────────────────────────────────────────────
# GATE STAFF — QR Verify & Entry/Exit
# ──────────────────────────────────────────────────────────────

@events.route("/gate/<int:venue_id>")
@login_required
def gate_scanner(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    return render_template("events/gate_scanner.html", venue=venue)


@events.route("/gate/verify/<qr_token>", methods=["GET", "POST"])
@login_required
def verify_qr(qr_token):
    booking = Booking.query.filter_by(qr_token=qr_token).first()
    if not booking:
        return render_template("events/gate_verify.html",
                               booking=None, error="Invalid QR code.")

    now = datetime.utcnow()
    action_taken = None
    penalty = 0.0
    total_due = 0.0

    if request.method == "POST":
        action = request.form.get("action")

        if action == "entry" and booking.status == "confirmed":
            booking.status = "entered"
            booking.entry_time = now
            booking.slot.status = "occupied"
            db.session.commit()
            action_taken = "entry"
            flash(f"Entry logged for {booking.vehicle_number}.", "success")

        elif action == "exit" and booking.status == "entered":
            booking.exit_time = now
            penalty = booking.calculate_penalty()
            booking.overstay_penalty = penalty
            booking.status = "exited"
            # Free up the slot
            booking.slot.status = "available"
            booking.slot.zone.slots_available = min(
                booking.slot.zone.slots_available + 1,
                booking.slot.zone.total_slots
            )
            total_due = round(booking.base_amount + penalty, 2)
            booking.amount_paid = total_due
            booking.payment_status = "paid"
            db.session.commit()
            action_taken = "exit"
            flash(f"Exit logged. Total: ₹{total_due}. Penalty: ₹{penalty}.", "success")

    return render_template("events/gate_verify.html",
                           booking=booking, error=None,
                           action_taken=action_taken,
                           penalty=penalty, total_due=total_due, now=now)


# ──────────────────────────────────────────────────────────────
# UPGRADE TO ORGANIZER (self-service)
# ──────────────────────────────────────────────────────────────

@events.route("/become-organizer", methods=["POST"])
@login_required
def become_organizer():
    if current_user.role == "user":
        current_user.role = "organizer"
        db.session.commit()
        flash("You're now an organizer! Create your first venue.", "success")
    return redirect(url_for("events.organizer_dashboard"))
