from flask import Flask
from config import Config
from .extensions import db, login_manager, bcrypt


def create_app():
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static"
    )

    app.config.from_object(Config)

    # Initialize Extensions
    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)

    # --------------------------
    # Flask-Login Configuration
    # --------------------------
    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please login first."

    # --------------------------
    # Register Blueprints
    # --------------------------
    from .auth.routes import auth
    from .main.routes import main
    from .events.routes import events

    app.register_blueprint(auth)
    app.register_blueprint(main)
    app.register_blueprint(events)

    # --------------------------
    # Create Database Tables
    # --------------------------
    with app.app_context():
        db.create_all()

    return app