from flask import render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from datetime import datetime
from ..models import Vehicle, Notification, Conversation, Message
from ..extensions import db
from ..services.qr_service import generate_qr
from . import main


# ---------------------------
# HOME
# ---------------------------
@main.route("/")
def home():
    from ..models import Venue
    featured = Venue.query.filter_by(is_active=True).order_by(Venue.created_at.desc()).limit(6).all()
    cities = db.session.query(Venue.city).filter_by(is_active=True).distinct().all()
    cities = [c[0] for c in cities if c[0]]
    total_venues = Venue.query.filter_by(is_active=True).count()
    return render_template("home.html",
                           featured_venues=featured,
                           cities=cities,
                           total_venues=total_venues)


# ---------------------------
# LEGAL / INFO PAGES (public)
# ---------------------------
@main.route("/terms")
def terms():
    return render_template("terms.html")

@main.route("/privacy")
def privacy():
    return render_template("privacy.html")

@main.route("/pricing")
def pricing():
    return render_template("pricing.html")

@main.route("/faq")
def faq():
    return render_template("faq.html")

@main.route("/cookies")
def cookies():
    return render_template("cookies.html")



# ---------------------------
# DASHBOARD
# ---------------------------
@main.route("/dashboard")
@login_required
def dashboard():
    vehicles = current_user.vehicles
    vehicle_ids = [v.id for v in vehicles]

    # All notifications (newest first) — full count for badge
    all_notifications = Notification.query.filter(
        Notification.vehicle_id.in_(vehicle_ids)
    ).order_by(Notification.timestamp.desc()).all()

    # Active conversations only — full count for badge
    active_conversations = Conversation.query.filter(
        Conversation.vehicle_id.in_(vehicle_ids),
        Conversation.active == True
    ).order_by(Conversation.created_at.desc()).all()

    return render_template(
        "dashboard.html",
        vehicles=vehicles,
        notifications=all_notifications,
        conversations=active_conversations,
        now_hour=datetime.now().hour,
    )


# ---------------------------
# ADD VEHICLE
# ---------------------------
@main.route("/add_vehicle", methods=["POST"])
@login_required
def add_vehicle():
    vehicle_number = request.form["vehicle_number"]

    vehicle = Vehicle(
        vehicle_number=vehicle_number,
        user_id=current_user.id
    )
    db.session.add(vehicle)
    db.session.commit()

    qr_path = generate_qr(vehicle.unique_code)
    vehicle.qr_image = qr_path
    db.session.commit()

    flash("Vehicle added successfully!", "success")
    return redirect(url_for("main.dashboard"))


# ---------------------------
# DELETE VEHICLE
# ---------------------------
@main.route("/delete_vehicle/<int:vehicle_id>", methods=["POST"])
@login_required
def delete_vehicle(vehicle_id):
    vehicle = Vehicle.query.get_or_404(vehicle_id)

    # Security: only owner can delete
    if vehicle.user_id != current_user.id:
        flash("Unauthorized action.", "error")
        return redirect(url_for("main.dashboard"))

    # Remove associated QR image
    import os
    from flask import current_app
    if vehicle.qr_image:
        qr_path = os.path.join(current_app.root_path, "static", vehicle.qr_image)
        if os.path.exists(qr_path):
            os.remove(qr_path)

    # Cascade: delete conversations + messages + notifications
    for convo in Conversation.query.filter_by(vehicle_id=vehicle.id).all():
        Message.query.filter_by(conversation_id=convo.id).delete()
        db.session.delete(convo)
    Notification.query.filter_by(vehicle_id=vehicle.id).delete()
    db.session.delete(vehicle)
    db.session.commit()

    flash("Vehicle removed successfully.", "success")
    return redirect(url_for("main.dashboard"))


# ---------------------------
# NOTIFY OWNER (PUBLIC)
# ---------------------------
@main.route("/notify/<code>", methods=["GET", "POST"])
def notify(code):
    vehicle = Vehicle.query.filter_by(unique_code=code).first()

    if not vehicle:
        return "Invalid QR Code"

    if request.method == "POST":
        issue_type = request.form.get("issue_type")

        notification = Notification(issue_type=issue_type, vehicle_id=vehicle.id)
        db.session.add(notification)

        conversation = Conversation(vehicle_id=vehicle.id)
        db.session.add(conversation)
        db.session.commit()

        first_message = Message(
            conversation_id=conversation.id,
            sender_type="scanner",
            content=f"Issue reported: {issue_type}"
        )
        db.session.add(first_message)
        db.session.commit()

        owner_phone = vehicle.owner.phone if vehicle.owner else None
        return render_template(
            "notify.html",
            vehicle=vehicle,
            conversation_id=conversation.id,
            owner_phone=owner_phone,
            notification_sent=True,
        )

    return render_template("notify.html", vehicle=vehicle)


# ---------------------------
# PUBLIC CHAT (scanner side)
# ---------------------------
@main.route("/chat/<int:conversation_id>", methods=["GET", "POST"])
def chat(conversation_id):
    conversation = Conversation.query.get_or_404(conversation_id)

    if request.method == "POST":
        # Block new messages if resolved
        if not conversation.active:
            return redirect(url_for("main.chat", conversation_id=conversation.id))

        message = Message(
            conversation_id=conversation.id,
            sender_type="scanner",
            content=request.form.get("message")
        )
        db.session.add(message)
        db.session.commit()
        return redirect(url_for("main.chat", conversation_id=conversation.id))

    messages = conversation.messages
    return render_template("chat.html", conversation=conversation, messages=messages)


# ---------------------------
# OWNER CHAT
# ---------------------------
@main.route("/owner/chat/<int:conversation_id>", methods=["GET", "POST"])
@login_required
def owner_chat(conversation_id):
    conversation = Conversation.query.get_or_404(conversation_id)

    if conversation.vehicle_id not in [v.id for v in current_user.vehicles]:
        return "Unauthorized"

    if request.method == "POST":
        if not conversation.active:
            return redirect(url_for("main.owner_chat", conversation_id=conversation.id))

        message = Message(
            conversation_id=conversation.id,
            sender_type="owner",
            content=request.form.get("message")
        )
        db.session.add(message)
        db.session.commit()
        return redirect(url_for("main.owner_chat", conversation_id=conversation.id))

    messages = conversation.messages
    return render_template(
        "owner_chat.html",
        conversation=conversation,
        messages=messages
    )


# ---------------------------
# RESOLVE CONVERSATION
# ---------------------------
@main.route("/owner/chat/<int:conversation_id>/resolve", methods=["POST"])
@login_required
def resolve_conversation(conversation_id):
    conversation = Conversation.query.get_or_404(conversation_id)

    if conversation.vehicle_id not in [v.id for v in current_user.vehicles]:
        return "Unauthorized"

    conversation.active = False
    conversation.resolved_at = datetime.utcnow()

    # Add a system message so both sides see it
    system_msg = Message(
        conversation_id=conversation.id,
        sender_type="system",
        content="✅ Issue marked as resolved by the owner."
    )
    db.session.add(system_msg)
    db.session.commit()

    flash("Issue marked as resolved!", "success")
    return redirect(url_for("main.dashboard"))


# ---------------------------
# ALL NOTIFICATIONS (owner)
# ---------------------------
@main.route("/owner/notifications")
@login_required
def all_notifications():
    vehicle_ids = [v.id for v in current_user.vehicles]
    page = request.args.get("page", 1, type=int)

    pagination = Notification.query.filter(
        Notification.vehicle_id.in_(vehicle_ids)
    ).order_by(Notification.timestamp.desc()).paginate(page=page, per_page=20, error_out=False)

    # Map vehicle_id → vehicle_number for display
    vehicles_map = {v.id: v.vehicle_number for v in current_user.vehicles}

    return render_template(
        "notifications_all.html",
        pagination=pagination,
        notifications=pagination.items,
        vehicles_map=vehicles_map,
    )


# ---------------------------
# ALL CHATS (owner)
# ---------------------------
@main.route("/owner/chats")
@login_required
def all_chats():
    vehicle_ids = [v.id for v in current_user.vehicles]
    tab = request.args.get("tab", "active")  # "active" or "resolved"
    page = request.args.get("page", 1, type=int)

    base_q = Conversation.query.filter(Conversation.vehicle_id.in_(vehicle_ids))

    if tab == "resolved":
        q = base_q.filter(Conversation.active == False).order_by(Conversation.resolved_at.desc())
    else:
        q = base_q.filter(Conversation.active == True).order_by(Conversation.created_at.desc())

    pagination = q.paginate(page=page, per_page=20, error_out=False)
    vehicles_map = {v.id: v.vehicle_number for v in current_user.vehicles}

    # Counts for tab badges
    active_count   = base_q.filter(Conversation.active == True).count()
    resolved_count = base_q.filter(Conversation.active == False).count()

    return render_template(
        "chats_all.html",
        pagination=pagination,
        conversations=pagination.items,
        vehicles_map=vehicles_map,
        tab=tab,
        active_count=active_count,
        resolved_count=resolved_count,
    )