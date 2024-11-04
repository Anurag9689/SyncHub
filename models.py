from utils import IST
from enum import Enum
from dotenv import load_dotenv
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

if not load_dotenv():
    print("Could not load .env file or it is empty. Please check if it exists and is readable.")
    exit(1)

db = SQLAlchemy()


class ResetQuestions(Enum):
    MOTHERS_MOTHER_NAME = 'What is your mother\'s mother name? (small letters, one word)'
    GRANDFATHER_NAME = 'What is your GRANDFATHER\'s name? (small letters, one word)'
    FAV_NUMBER = 'What is your favorite number? (Number or Name, answer as you like)'


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(128), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False)
    rst_ques = db.Column(db.Enum(ResetQuestions), nullable=False, default=ResetQuestions.GRANDFATHER_NAME)
    rst_ans = db.Column(db.String(32), nullable=False)
    token = db.Column(db.String(1024), nullable=True)

    storage = db.relationship('Storage', backref='user', lazy=True)

    def set_password(self, password):
        self.password = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password, password)


class Storage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    folder = db.Column(db.String(64), nullable=False)
    local_obj_link = db.Column(db.String(256), nullable=True)
    s3_obj_link = db.Column(db.String(256), nullable=True)
    syncd = db.Column(db.Boolean, default=False, nullable=False)
    is_bucket = db.Column(db.Boolean, default=False, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=IST, nullable=False)
    meta_data = db.Column(db.JSON, nullable=True)

    parent_id = db.Column(db.Integer, db.ForeignKey('storage.id'), nullable=True)
    children = db.relationship('Storage', backref=db.backref('parent', remote_side=[id]), lazy=True)