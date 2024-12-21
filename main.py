import os
import time
import json
import random
import mimetypes
from flask_cors import CORS
from datetime import timedelta
from werkzeug.utils import secure_filename
from models import db, User, Storage, ResetQuestions
from flask import Flask, jsonify, request, Blueprint, url_for, send_file
from flask_jwt_extended import JWTManager, jwt_required, create_access_token, get_jwt_identity
from utils import (send_emails_concurrently, get_otp_list, put_otp_list, generate_otp_email, 
				   create_bucket, create_folder, upload_file, check_internet, get_fernet_key, decrypt_message)

from flask_apscheduler import APScheduler

# Create Flask app
app = Flask(__name__)
CORS(app)

# Scheduler configuration
class Config:
    SCHEDULER_API_ENABLED = True

try:
	from dotenv import load_dotenv
	if not load_dotenv():
		print("Could not load .env file or it is empty. Please check if it exists and is readable.")
		exit(1)
except Exception as e:
	print("""
	Please create a .env file & set all variables accordingly.
	""")
	raise e

# Get environment variables
SQLALCHEMY_DATABASE_URI = os.getenv('SQLALCHEMY_DATABASE_URI')
SECRET_KEY = os.getenv('SECRET_KEY')
PORT = int(os.getenv('PORT', 8001))
DEBUG = os.getenv('DEBUG', 'True').lower() == 'true'
SENDER_EMAIL = os.getenv('SENDER_EMAIL', 'feignbird@gmail.com')
SENDER_EMAIL_KEY = os.getenv('SENDER_EMAIL_KEY', None)

assert SENDER_EMAIL_KEY != None and SENDER_EMAIL_KEY.strip(), "SENDER_EMAIL_KEY should not be none or empty."

# Configure SQLite3 connection for registration/login
app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
# Set the secret key and encode it for registration/login
app.config['SECRET_KEY'] = SECRET_KEY.encode('utf-8')

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(days=365)

# Initialize SQLAlchemy
db.init_app(app)

with app.app_context():
	db.create_all()


def s3_syncer():
	with app.app_context():
		scheduler.pause()
		if check_internet():

			def bucket_sessioner(user, node, depth=0, parent_path="/"):
				print(f'{"-"*depth} - node.id: {node['id']} - node.folder: {node['folder']}')
				storage = db.session.get(Storage, node['id'])
				if node['is_bucket']:
					if not node['meta_data'].get('s3_bucket_name', None):
						s3_bucket_name = f'{node['folder']}--{user.id}--{time.time_ns()}'
						create_bucket(s3_bucket_name)
						node['meta_data']['s3_bucket_name'] = s3_bucket_name
						storage.meta_data = json.dumps(node['meta_data'])
						db.session.commit()
						parent_path = os.path.join(parent_path, s3_bucket_name)
					else:
						parent_path = os.path.join(parent_path, node['meta_data'].get('s3_bucket_name', None))
				elif not (node['is_bucket'] or node['local_obj_path']):
					if not node['meta_data'].get('s3_key_path', None):
						s3_folder_name = node['folder']
						key = os.path.join(parent_path, s3_folder_name)
						create_folder(key.strip('/ ') + '/')
						node['meta_data']['s3_key_path'] = s3_folder_name
						storage.meta_data = json.dumps(node['meta_data'])
						db.session.commit()
						parent_path = os.path.join(parent_path, s3_folder_name)
					else:
						parent_path = os.path.join(parent_path, node['meta_data'].get('s3_key_path', None))
				elif node['local_obj_path'] and not node['syncd']:
					s3_obj_link = upload_file(parent_path, node['local_obj_path'])
					if s3_obj_link:
						storage.s3_obj_link = s3_obj_link
						storage.syncd = True
						db.session.commit()
				for child_node in node['children']:
					bucket_sessioner(user, child_node, depth=depth+1, parent_path=parent_path)
				storage.syncd = True
				db.session.commit()

				print(f"""
		  		Synced Node => 
					user_id: {user.id}
					user_name: {user.username}
					node_id: {node['id']}
					node_name: {node['folder']}
					""", flush=True)

			try:
				for user in db.session.query(User).all():
					store_tree = user.get_storage_tree(generate_url=False)
					for bucket_name, bucket_info in store_tree.items():
						print(f"Processing bucket {bucket_name} for user: {user.username} | user_id: {user.id}", flush=True)
						bucket_sessioner(user, bucket_info)
			except Exception as e:
				print(f"Not able to sync because of {e}")
				raise
		else:
			print("No internet. Not able to sync right now. ¯\\_(ツ)_/¯ ")
		scheduler.resume()



if not os.environ.get("WERKZEUG_RUN_MAIN") == "true":
	app.config.from_object(Config())

	# Initialize the scheduler
	scheduler = APScheduler()
	scheduler.init_app(app)
	scheduler.start()

	# Add the example task to the scheduler
	scheduler.add_job(
		id='S3_SYNC',
		func=s3_syncer,
		trigger='interval',  # Interval-based trigger
		seconds=60  # Run every 60 seconds
	)



UPLOAD_PATH = "./uploads"
os.makedirs(UPLOAD_PATH, exist_ok=True)

OTP_STORE_PATH = "./instance/otps.json"
if not os.path.exists(OTP_STORE_PATH):
	put_otp_list(OTP_STORE_PATH, [])


# Define HTTP status codes
http_status_codes = {
	# 2xx Success
	'HTTP_200_OK': 200,
	'HTTP_201_CREATED': 201,
	'HTTP_202_ACCEPTED': 202,
	'HTTP_203_NON_AUTHORITATIVE_INFORMATION': 203,
	'HTTP_204_NO_CONTENT': 204,
	'HTTP_205_RESET_CONTENT': 205,
	'HTTP_206_PARTIAL_CONTENT': 206,
	'HTTP_207_MULTI_STATUS': 207,
	'HTTP_208_ALREADY_REPORTED': 208,
	'HTTP_226_IM_USED': 226,

	# 4xx Client Error
	'HTTP_400_BAD_REQUEST': 400,
	'HTTP_401_UNAUTHORIZED': 401,
	'HTTP_402_PAYMENT_REQUIRED': 402,
	'HTTP_403_FORBIDDEN': 403,
	'HTTP_404_NOT_FOUND': 404,
	'HTTP_405_METHOD_NOT_ALLOWED': 405,
	'HTTP_406_NOT_ACCEPTABLE': 406,
	'HTTP_407_PROXY_AUTHENTICATION_REQUIRED': 407,
	'HTTP_408_REQUEST_TIMEOUT': 408,
	'HTTP_409_CONFLICT': 409,

	# 5xx Server Error
	'HTTP_500_INTERNAL_SERVER_ERROR': 500,
	'HTTP_501_NOT_IMPLEMENTED': 501,
	'HTTP_502_BAD_GATEWAY': 502,
	'HTTP_503_SERVICE_UNAVAILABLE': 503,
}

# Create a Blueprint for the views
views_bp = Blueprint('views', __name__)


@views_bp.route('/get_questions', methods=['GET'], strict_slashes=False)
def get_questions():
	return jsonify({'questions' : [q.value for q in ResetQuestions._member_map_.values()]}), http_status_codes['HTTP_200_OK']

# Endpoint for user login and JWT token generation
@views_bp.route('/register', methods=['POST'], strict_slashes=False)
def register():
	data = request.json
	username = data.get('username')
	email = data.get('email')
	password1 = data.get('password1')
	password2 = data.get('password2')
	ques = data.get('question')
	ans = data.get('answer')
	print("data: ", request.json)

	if password1 != password2:
		return jsonify({'message' : 'Password1 & Password2 do no match, Please enter a same password'}), http_status_codes['HTTP_403_FORBIDDEN']
	if not (ques.strip() and email.strip() and username.strip() and ans.strip()):
		return jsonify({'message' : 'Information is not provided completely.'}), http_status_codes['HTTP_400_BAD_REQUEST']
	
	# Create new user 
	new_user = User(username=username, email=email, password=password1, 
				rst_ques = [q for q in ResetQuestions._member_map_.values() if q.value.strip() == ques.strip()][0], 
				rst_ans = ans)
	new_user.set_password(password1)
	# new_user.token = create_access_token(identity=email)
	db.session.add(new_user)

	try:
		db.session.commit()
	except Exception as e:
		return jsonify({'message' : 'A user with same email or username already exists.'}), http_status_codes['HTTP_400_BAD_REQUEST']

	if check_internet():
		# Send emails concurrently
		otp = "".join(str(random.randint(0,9)) for _ in range(6))
		otp_list = get_otp_list(OTP_STORE_PATH)
		otp_list.append({'id':new_user.id, 'otp' : otp})
		put_otp_list(OTP_STORE_PATH, otp_list)
		subject = 'OTP verification of the user at SyncHub'
		email_html = generate_otp_email(otp)
		send_emails_concurrently(SENDER_EMAIL, SENDER_EMAIL_KEY, [new_user.email], subject, email_html)
		return jsonify({
			"message":"OTP sent, Checkout the email", 
			"user_id" : new_user.id,
			"otp_required" : True
		}), 201
	else:
		if not new_user.token:
			access_token = create_access_token(identity=new_user.email)
			new_user.token = access_token
			db.session.commit()
		return jsonify({
			"message" : "No OTP required, Please try to login directly !!",
			"user_id" : new_user.id,
			"otp_required" : False
		}), 201


@views_bp.route('/verify', methods=['POST'], strict_slashes=False)
def register_verification():
	data = request.json
	user_id = int(data.get('user_id'))
	otp = data.get('otp')
	print("data: ", data)

	if not (user_id and otp.strip()):
		return jsonify({"message": "User Id and OTP are required"}), http_status_codes['HTTP_400_BAD_REQUEST']

	user = db.session.get(User, user_id)

	if user is None or get_otp_list(OTP_STORE_PATH, user_id) != otp:
		return jsonify({"message": "Invalid User or OTP"}), 401
	
	if not user.token:
		access_token = create_access_token(identity=user.email)
		user.token = access_token
		db.session.commit()

		otp_list = get_otp_list(OTP_STORE_PATH)
		print("otp_list (before): ", otp_list)
		index_to_remove = None
		for index, otp_json in enumerate(otp_list):
			if otp_json['id'] == user_id and otp_json['otp'] == otp:
				index_to_remove = index
				break
		otp_list.pop(index_to_remove)
		print("otp_list (after): ", otp_list)
		put_otp_list(OTP_STORE_PATH, otp_list)

	return jsonify(token=user.token), 200



@views_bp.route('/login', methods=['POST'], strict_slashes=False)
def login():
	data = request.json
	username_or_email = data.get('username_email')
	password = data.get('password')

	if not (username_or_email.strip() and password.strip()):
		return jsonify({"message": "Email and password are required"}), 400

	user = None

	if "@" in username_or_email:
		user = User.query.filter_by(email=username_or_email).first()
	if not user:
		user = User.query.filter_by(username=username_or_email).first()
	
	if user is None or not user.check_password(password):
		return jsonify({"message": "Invalid username, email or password"}), 401
	
	if not user.token:
		return jsonify(message="Please confirm your registration by filling up the OTP sent on your email into our verify page"), http_status_codes['HTTP_406_NOT_ACCEPTABLE']

	return jsonify(token=user.token), 200


@views_bp.route('/forgot_password', methods=['POST'], strict_slashes=False)
def forgot_password():
	data = request.json
	email = data.get('email')
	ques = data.get('question')
	ans = data.get('answer')
	password1 = data.get('password1')
	password2 = data.get('password2')

	user = User.query.filter_by(email=email).first()
	if not (email.strip() and ques.strip() and ans.strip()):
		return jsonify({'message' : 'The provided data is either empty or incorrect or invalid.'}), http_status_codes['HTTP_400_BAD_REQUEST']
	if not user:
		return jsonify({'message' : 'user do no exist, Please enter correct email.'}), http_status_codes['HTTP_403_FORBIDDEN']
	if user.rst_ques.value.strip() != ques.strip():
		return jsonify({'message' : 'Question not matches, Please enter correct question.'}), http_status_codes['HTTP_403_FORBIDDEN']	
	if user.rst_ans.strip() != ans.strip():
		return jsonify({'message' : 'Answer not matches, Please enter correct answer.'}), http_status_codes['HTTP_403_FORBIDDEN']
	if password1.strip() != password2.strip():
		return jsonify({'message' : 'Password1 not matches with password2, Please enter same password for both.'}), http_status_codes['HTTP_403_FORBIDDEN']

	# Create new user
	access_token = create_access_token(identity=email)
	user.set_password(password1)
	user.token = access_token
	db.session.commit()
	return jsonify(token=user.token), 201


def is_fully_authorized(current_user_email):
	current_user_email = get_jwt_identity()
	current_user = User.query.filter_by(email=current_user_email).first()
	if not current_user:
		print("No user found with the provided email.")
		return False, (jsonify({"message": "User not found."}), 404), current_user

	# Extract the token from the Authorization header
	if 'Authorization' in request.headers:
		auth_header = request.headers['Authorization']
		request_token = auth_header.split(' ')[1] if len(auth_header.split(' ')) == 2 else None
	else:
		request_token = None

	if not request_token:
		print("No JWT provided in the request.")
		return False, (jsonify({"message": "Missing JWT token."}), 401), current_user

	# Compare the request token with the token stored in the database
	if current_user.token != request_token:
		print("Token mismatch. User:", current_user.token, "Request:", request_token)
		return False, (jsonify({"message": "User not authenticated."}), 401), current_user

	return True, None, current_user


@views_bp.route('/dashboard', methods=['GET'], strict_slashes=False)
@jwt_required()
def dashboard():
	current_user_email = get_jwt_identity()
	valid, json_val, current_user = is_fully_authorized(current_user_email)
	if not valid:
		return json_val

	profile = {
		"user_id" : current_user.id,
		"username" : current_user.username,
		"email" : current_user.email,
		"reset_question" : current_user.rst_ques.value,
		"reset_answer" : current_user.rst_ans,
		"storage" : current_user.get_storage_tree()
	}
	return jsonify(profile), http_status_codes['HTTP_200_OK']


@views_bp.route('/get_file/<object_hash>', methods=['GET'])
def get_file(object_hash:str):
	storage_obj = db.session.query(Storage).get(int(decrypt_message(object_hash.encode(), get_fernet_key(SECRET_KEY))))
	if not storage_obj or not storage_obj.local_obj_link:
		return jsonify({"message": "File not found."}), http_status_codes['HTTP_404_NOT_FOUND']
	file_path = storage_obj.local_obj_link
	return send_file(file_path, mimetypes.guess_type(file_path)[0], as_attachment=False)


@views_bp.route('/create_bucket', methods=['POST'], strict_slashes=False)
@jwt_required()
def create_local_bucket():
	current_user_email = get_jwt_identity()
	valid, json_val, current_user = is_fully_authorized(current_user_email)
	if not valid:
		return json_val
	data = request.json
	bucket_name = secure_filename(data.get('bucket_name', None)).lower()
	meta_data = data.get('metadata', None)
	if not bucket_name:
		return jsonify({"message" : "Please POST the bucket name."}), http_status_codes['HTTP_406_NOT_ACCEPTABLE']

	same_user_bucket = Storage.query.filter_by(user_id=current_user.id, is_bucket=True, folder=bucket_name)
	if same_user_bucket.count() > 0:
		return jsonify(message = "Same name bucket already exists. Please enter a unique bucket name"), http_status_codes['HTTP_409_CONFLICT']

	new_storage = Storage(
		folder=bucket_name,
		syncd=False,
		is_bucket=True,
		user_id=current_user.id,
		meta_data=json.dumps(meta_data)
	)
	db.session.add(new_storage)
	db.session.commit()

	return jsonify({'status' : 'BUCKET_CREATED', 'bucket_id' : new_storage.id, "user_id" : current_user.id, **data}), http_status_codes['HTTP_201_CREATED']


@views_bp.route('/create_folder', methods=['POST'], strict_slashes=False)
@jwt_required()
def create_local_folder():
	current_user_email = get_jwt_identity()
	valid, json_val, current_user = is_fully_authorized(current_user_email)
	if not valid:
		return json_val
	data = request.json
	folder_name = secure_filename(data.get('folder_name')).lower()
	meta_data = data.get('metadata')
	parent_id = data.get('parent_id')
	if not folder_name:
		return jsonify({"message" : "Please POST 'folder_name' correctly."}), http_status_codes['HTTP_406_NOT_ACCEPTABLE']
	if not parent_id:
		return jsonify({"message" : "Please POST 'parent_id' correctly whether it is a bucket or a folder."}), http_status_codes['HTTP_406_NOT_ACCEPTABLE']
	
	same_user_folder = Storage.query.filter_by(user_id=current_user.id, parent_id=parent_id, is_bucket=False, folder=folder_name)
	if same_user_folder.count() > 0:
		return jsonify(message = "Same name folder already exists. Please enter a unique folder name"), http_status_codes['HTTP_409_CONFLICT']

	new_storage = Storage(
		folder = folder_name,
		syncd=False,
		is_bucket=False,
		user_id = current_user.id,
		meta_data = json.dumps(meta_data),
		parent_id = parent_id
	)

	db.session.add(new_storage)
	db.session.commit()

	return jsonify({'status' : 'FOLDER_CREATED', 'folder_id' : new_storage.id, "user_id" : current_user.id, **data}), http_status_codes['HTTP_201_CREATED']


@views_bp.route('/create_object', methods=['POST'], strict_slashes=False)
@jwt_required()
def create_local_object():
	current_user_email = get_jwt_identity()
	valid, json_val, current_user = is_fully_authorized(current_user_email)
	if not valid:
		return json_val

	try:
		object_file = request.files['object']
		object_name = secure_filename(object_file.filename).lower()
	except Exception as e:
		return jsonify({"message" : f"Please POST 'object' file correctly. {str(e)}"}), http_status_codes['HTTP_406_NOT_ACCEPTABLE']

	metadata = None
	try:
		metadata = json.loads(request.form['metadata'])
	except Exception as e:
		print(f"Metadata error: {str(e)}")

	parent_id = request.form['parent_id']
	if not parent_id:
		return jsonify({"message" : "Please POST 'parent_id' correctly whether it is a bucket or a folder."}), http_status_codes['HTTP_406_NOT_ACCEPTABLE']

	# Define the path to save the file
	file_path = os.path.join(UPLOAD_PATH, object_name)
	try:
		object_file.save(file_path)
		print(f"File saved at {file_path}")
	except Exception as e:
		return jsonify({"message": f"Failed to save file. {str(e)}"}), http_status_codes['HTTP_500_INTERNAL_SERVER_ERROR']
	
	same_user_object = Storage.query.filter_by(user_id=current_user.id, parent_id=int(parent_id), is_bucket=False, folder=object_name)
	if same_user_object.count() > 0:
		return jsonify(message = "Same name object already exists. Please rename the object uniquely."), http_status_codes['HTTP_409_CONFLICT']

	new_storage = Storage(
		folder = object_name,
		local_obj_link = file_path,
		syncd=False,
		is_bucket=False,
		user_id = current_user.id,
		meta_data = json.dumps(metadata),
		parent_id = parent_id
	)

	db.session.add(new_storage)
	db.session.commit()

	return jsonify({'status' : 'OBJECT_CREATED', 
				 'object_id' : new_storage.id, 
				 'object_name' : new_storage.folder, 
				 'parent_id' : new_storage.parent_id,
				 'user_id' : new_storage.user_id,
				 'local_obj_path' : new_storage.local_obj_link,
				 'metadata' : metadata
				 }), http_status_codes['HTTP_201_CREATED']


@views_bp.route('/delete', methods=['DELETE'], strict_slashes=False)
@jwt_required()
def delete_local_object():
    current_user_email = get_jwt_identity()
    valid, json_val, current_user = is_fully_authorized(current_user_email)
    if not valid:
        return json_val
	
	# user can delete a bucket
	# - Need to delete every object & folder under this bucket
	# - and then delete this bucket
	# user can delete a folder
	# - Need to delete every object under this folder
	# - and then delete this folder
	# user can delete a particular object
	# - only need to delete that object

    # Get `object_id` from query parameters
    object_id = request.args.get('object_id', type=int)
    
    if not object_id:
        return jsonify({"message": "Please provide a valid object_id."}), 400
    
    # Fetch the storage object from the database for the current user
    storage_obj = Storage.query.filter_by(id=object_id, user_id=current_user.id).first()
    if not storage_obj:
        return jsonify({"message": "Object not found or unauthorized access."}), 404
    
    def delete_recursive(obj):
        # Recursively delete children if it's a bucket or folder
        if obj.children:
            for child in obj.children:
                delete_recursive(child)
        
        # Delete the file from the local filesystem if it exists
        if obj.local_obj_link:
            try:
                os.remove(obj.local_obj_link)
            except FileNotFoundError:
                print(f"File {obj.local_obj_link} not found during deletion.")
            except Exception as e:
                print(f"Error deleting file {obj.local_obj_link}: {str(e)}")

        # Finally, delete the object record from the database
        db.session.delete(obj)

    # Determine if it's a bucket, folder, or individual file and delete accordingly
    if storage_obj.is_bucket or storage_obj.parent_id:
        # If it's a bucket or folder, delete recursively
        delete_recursive(storage_obj)
    else:
        # Otherwise, just delete the single object/file
        if storage_obj.local_obj_link:
            try:
                os.remove(storage_obj.local_obj_link)
            except FileNotFoundError:
                print(f"File {storage_obj.local_obj_link} not found during deletion.")
            except Exception as e:
                print(f"Error deleting file {storage_obj.local_obj_link}: {str(e)}")
        
        db.session.delete(storage_obj)

    db.session.commit()
    return jsonify({"message": "Object deleted successfully."}), 204



# Configure JWT for authentication
app.config['JWT_SECRET_KEY'] = app.config['SECRET_KEY']
jwt = JWTManager(app)

app.register_blueprint(views_bp)



if __name__ == '__main__':
	app.run('0.0.0.0', port=PORT, debug=DEBUG)
