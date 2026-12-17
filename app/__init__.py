from flask import Flask


def create_app():
    app = Flask(__name__)

    from app.routes import main
    app.register_blueprint(main)

    # Add the admin/blocking columns to the database if they are missing.
    try:
        from app.admin import ensure_schema
        ensure_schema()
    except Exception as exc:  # database not reachable yet
        print("Could not update the database for the admin feature:", exc)

    return app