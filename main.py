import os
import random
from flask_cors import CORS
from datetime import timedelta
from werkzeug.utils import secure_filename
from flask import Flask, jsonify, request, Blueprint
from flask_jwt_extended import JWTManager, jwt_required, create_access_token, get_jwt_identity
from models import db, User, Storage, ResetQuestions
from utils import send_emails_concurrently, get_otp_list, put_otp_list, generate_otp_email, IST
	# parse_datetime, upload_file_to_s3, image_from_base64, 
	# get_file_info_from_data_url, test_base64_decoding, add_timezone_factor

# Create Flask app
app = Flask(__name__)
CORS(app)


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

if not os.path.exists("./otps.json"):
	put_otp_list([])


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
	db.session.commit()


	# Send emails concurrently
	otp = "".join(str(random.randint(0,9)) for _ in range(6))
	otp_list = get_otp_list()
	otp_list.append({'id':new_user.id, 'otp' : otp})
	put_otp_list(otp_list)
	subject = 'OTP verification of the user at SyncHub'
	email_html = generate_otp_email(otp)
	send_emails_concurrently(SENDER_EMAIL, SENDER_EMAIL_KEY, [new_user.email], subject, email_html)

	return jsonify({
		"message":"OTP sent, Checkout the email", 
		"user_id" : new_user.id 
	}), 201


@views_bp.route('/verify', methods=['POST'], strict_slashes=False)
def register_verification():
	data = request.json
	user_id = data.get('user_id')
	otp = data.get('otp')

	if not (user_id and otp.strip()):
		return jsonify({"message": "User Id and OTP are required"}), http_status_codes['HTTP_400_BAD_REQUEST']

	user = User.query.get(user_id)

	if user is None or get_otp_list(user_id) != otp:
		return jsonify({"message": "Invalid User or OTP"}), 401
	
	if not user.token:
		access_token = create_access_token(identity=user.email)
		user.token = access_token
		db.session.commit()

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
	else:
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


# Configure JWT for authentication
app.config['JWT_SECRET_KEY'] = app.config['SECRET_KEY']
jwt = JWTManager(app)

app.register_blueprint(views_bp)



if __name__ == '__main__':
	app.run('0.0.0.0', port=PORT, debug=DEBUG)
