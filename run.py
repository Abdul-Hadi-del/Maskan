import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Debug mode shows errors in the browser. Never leave it on for a live site.
    # On your laptop, add MASKAN_DEBUG=1 to the .env file.
    app.run(debug=os.getenv("MASKAN_DEBUG") == "1")
