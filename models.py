import os
import pytz
import json
from enum import Enum
from flask import url_for
from datetime import datetime
from dotenv import load_dotenv
from utils import get_fernet_key, encrypt_message
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# Initialize IST timezone
IST = pytz.timezone('Asia/Kolkata')

if not load_dotenv():
    print("Could not load .env file or it is empty. Please check if it exists and is readable.")
    exit(1)

SECRET_KEY = os.getenv('SECRET_KEY')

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

    def get_storage_tree(self, generate_url:bool=True):
        user_storage_records = Storage.query.filter_by(user_id=self.id).all()

        storage_dict = {record.id: record for record in user_storage_records}

        storage_tree = {}

        def build_tree(node_id):
            node = storage_dict[node_id]

            node_data = {
                'id': node.id,
                'folder': node.folder,
                'local_obj_path': node.local_obj_link,
                'local_obj_link' : (url_for('views.get_file', 
                                        object_hash=encrypt_message(str(node.id), get_fernet_key(SECRET_KEY)), 
                                        _external=True) 
                                    if node.local_obj_link else None) if generate_url else None,
                's3_obj_link': node.s3_obj_link,
                'syncd': node.syncd,
                'is_bucket': node.is_bucket,
                'created_at': node.created_at.isoformat(),
                'meta_data': json.loads(node.meta_data),
                'children': []
            }

            for child in node.children:
                node_data['children'].append(build_tree(child.id))

            return node_data

        for record in user_storage_records:
            if record.parent_id is None and record.is_bucket:  # Root-level (bucket)
                storage_tree[record.folder] = build_tree(record.id)

        return storage_tree



class Storage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    folder = db.Column(db.String(64), nullable=False)
    local_obj_link = db.Column(db.String(256), nullable=True)
    s3_obj_link = db.Column(db.String(256), nullable=True)
    syncd = db.Column(db.Boolean, default=False, nullable=False)
    is_bucket = db.Column(db.Boolean, default=False, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now(IST), nullable=False)
    meta_data = db.Column(db.JSON, nullable=True)

    parent_id = db.Column(db.Integer, db.ForeignKey('storage.id'), nullable=True)
    children = db.relationship('Storage', backref=db.backref('parent', remote_side=[id]), lazy=True)