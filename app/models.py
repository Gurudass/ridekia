from .extensions import db
from flask_login import UserMixin
from datetime import datetime
import uuid


class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True)
    phone = db.Column(db.String(15))
    password = db.Column(db.String(200))
    plan_type = db.Column(db.String(20), default="free")
    # Role: "user" | "organizer" | "gate_staff"
    role = db.Column(db.String(20), default="user")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    vehicles = db.relationship("Vehicle", backref="owner", lazy=True)
    venues   = db.relationship("Venue",   backref="organizer", lazy=True)
    bookings = db.relationship("Booking", backref="user", lazy=True)


class Vehicle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vehicle_number = db.Column(db.String(20))
    unique_code = db.Column(db.String(100), default=lambda: str(uuid.uuid4()))
    status = db.Column(db.String(20), default="active")
    qr_image = db.Column(db.String(200))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    issue_type = db.Column(db.String(100))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id"))


class Conversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    active = db.Column(db.Boolean, default=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    messages = db.relationship("Message", backref="conversation", lazy=True)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversation.id"))
    sender_type = db.Column(db.String(20))
    content = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


# ══════════════════════════════════════════════════════════════
#  PARKING SaaS MODELS — Phase 3
# ══════════════════════════════════════════════════════════════

class Venue(db.Model):
    """An event location: mall, stadium, IT park, religious site, etc."""
    id           = db.Column(db.Integer, primary_key=True)
    organizer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name         = db.Column(db.String(150), nullable=False)
    # Type: mall | stadium | it_park | religious | event | other
    venue_type   = db.Column(db.String(40), default="event")
    description  = db.Column(db.Text)
    address      = db.Column(db.String(300))
    city         = db.Column(db.String(80))
    event_name   = db.Column(db.String(150))    # e.g. "IPL – RCB vs MI"
    event_date   = db.Column(db.Date, nullable=True)
    image_url    = db.Column(db.String(300))
    is_active    = db.Column(db.Boolean, default=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    zones = db.relationship("ParkingZone", backref="venue",
                            cascade="all, delete-orphan", lazy=True)
    venue_bookings = db.relationship("Booking", backref="venue",
                                     lazy=True)

    @property
    def total_capacity(self):
        return sum(z.total_slots for z in self.zones)

    @property
    def total_available(self):
        return sum(z.slots_available for z in self.zones)

    @property
    def occupancy_pct(self):
        if self.total_capacity == 0:
            return 0
        return round((1 - self.total_available / self.total_capacity) * 100)


class ParkingZone(db.Model):
    """A zone/floor inside a venue (e.g. Zone A – Level 2 – Cars)."""
    id                  = db.Column(db.Integer, primary_key=True)
    venue_id            = db.Column(db.Integer, db.ForeignKey("venue.id"), nullable=False)
    name                = db.Column(db.String(80), nullable=False)  # "Zone A"
    floor               = db.Column(db.String(20), default="G")     # B2, B1, G, 1, 2…
    vehicle_type        = db.Column(db.String(20), default="car")   # car | bike | bus
    total_slots         = db.Column(db.Integer, default=50)
    slots_available     = db.Column(db.Integer, default=50)
    price_per_hour      = db.Column(db.Float, default=30.0)         # ₹/hr
    overstay_multiplier = db.Column(db.Float, default=2.0)          # 2× rate for overtime

    slots = db.relationship("ParkingSlot", backref="zone",
                            cascade="all, delete-orphan", lazy=True)


class ParkingSlot(db.Model):
    """Individual bay: A-01, B-12 …"""
    id          = db.Column(db.Integer, primary_key=True)
    zone_id     = db.Column(db.Integer, db.ForeignKey("parking_zone.id"), nullable=False)
    slot_number = db.Column(db.String(20), nullable=False)
    # Status: available | booked | occupied | maintenance
    status      = db.Column(db.String(20), default="available")

    slot_bookings = db.relationship("Booking", backref="slot", lazy=True)


class Booking(db.Model):
    """One parking reservation made by a user."""
    id             = db.Column(db.Integer, primary_key=True)
    user_id        = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    slot_id        = db.Column(db.Integer, db.ForeignKey("parking_slot.id"), nullable=False)
    venue_id       = db.Column(db.Integer, db.ForeignKey("venue.id"), nullable=False)
    vehicle_number = db.Column(db.String(20), nullable=False)
    booking_date   = db.Column(db.Date, nullable=False)
    booked_hours   = db.Column(db.Float, default=2.0)
    # Unique token — used for QR code at gate
    qr_token       = db.Column(db.String(64), unique=True,
                               default=lambda: uuid.uuid4().hex)
    # Status: confirmed | entered | exited | cancelled
    status         = db.Column(db.String(20), default="confirmed")
    # Payment
    payment_mode   = db.Column(db.String(20), default="cash")    # cash | online
    payment_status = db.Column(db.String(20), default="pending") # pending | paid
    amount_paid    = db.Column(db.Float, default=0.0)
    base_amount    = db.Column(db.Float, default=0.0)   # booked_hours × price_per_hour
    # Time tracking (gate logs)
    entry_time     = db.Column(db.DateTime, nullable=True)
    exit_time      = db.Column(db.DateTime, nullable=True)
    overstay_penalty = db.Column(db.Float, default=0.0)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def duration_hours(self):
        if self.entry_time and self.exit_time:
            return round((self.exit_time - self.entry_time).total_seconds() / 3600, 2)
        return 0

    @property
    def base_amount(self):
        return round(self.booked_hours * self.slot.zone.price_per_hour, 2)

    def calculate_penalty(self):
        """Compute overstay fee at exit time."""
        if not self.entry_time or not self.exit_time:
            return 0.0
        actual_hrs = (self.exit_time - self.entry_time).total_seconds() / 3600
        overstay   = max(0, actual_hrs - self.booked_hours)
        rate       = self.slot.zone.price_per_hour * self.slot.zone.overstay_multiplier
        return round(overstay * rate, 2)