from flask import Flask
from flask_cors import CORS
from routes import routes
from tran import tran

app = Flask(__name__)
CORS(app)  # ✅ Apply CORS to the *real* app

app.register_blueprint(routes)
app.register_blueprint(tran)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
