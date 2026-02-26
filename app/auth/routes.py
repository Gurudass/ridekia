from flask import render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from ..models import User
from ..extensions import db, bcrypt
from . import auth


# ── REGISTER ──────────────────────────────────────────────────────
@auth.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name     = request.form.get("name", "").strip()
        email    = request.form.get("email", "").strip().lower()
        phone    = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        # ── Validation ──
        errors = []
        if not name or len(name) > 100:
            errors.append("Name is required (max 100 characters).")
        if not email or len(email) > 120:
            errors.append("Valid email is required.")
        if not phone or len(phone) > 15:
            errors.append("Phone is required (max 15 characters).")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters.")

        # ── Duplicate email check ──
        if not errors and User.query.filter_by(email=email).first():
            errors.append("An account with this email already exists.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html",
                                   form_name=name, form_email=email, form_phone=phone)

        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")
        user = User(name=name, email=email, phone=phone, password=hashed_pw)
        db.session.add(user)
        db.session.commit()

        flash("Account created! Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html")


# ── LOGIN ─────────────────────────────────────────────────────────
@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for("main.dashboard"))

        flash("Invalid email or password. Please try again.", "error")
        return render_template("login.html", form_email=email)

    return render_template("login.html")


# ── LOGOUT ────────────────────────────────────────────────────────
@auth.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


# ── PROFILE / SETTINGS ────────────────────────────────────────────
@auth.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_info":
            name  = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            if not name or len(name) > 100:
                flash("Name is required (max 100 chars).", "error")
            elif len(phone) > 15:
                flash("Phone max 15 characters.", "error")
            else:
                current_user.name  = name
                current_user.phone = phone
                db.session.commit()
                flash("Profile updated!", "success")

        elif action == "change_password":
            current_pw = request.form.get("current_password", "")
            new_pw     = request.form.get("new_password", "")
            if not bcrypt.check_password_hash(current_user.password, current_pw):
                flash("Current password is incorrect.", "error")
            elif len(new_pw) < 6:
                flash("New password must be at least 6 characters.", "error")
            else:
                current_user.password = bcrypt.generate_password_hash(new_pw).decode("utf-8")
                db.session.commit()
                flash("Password changed successfully!", "success")

        return redirect(url_for("auth.profile"))

    return render_template("profile.html")