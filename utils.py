# utils.py
import os
import json
import boto3
import socket
import base64
import hashlib
import smtplib
import mimetypes
import threading
from email.mime.text import MIMEText
from cryptography.fernet import Fernet
from botocore.exceptions import ClientError
from email.mime.multipart import MIMEMultipart


try:
	from dotenv import load_dotenv
	if not load_dotenv():
		print("Could not load .env file or it is empty. Please check if it exists and is readable.")
		exit(1)
except Exception as e:
	print("Please create a .env file & set all variables accordingly.")
	raise e


def send_email(sender_email, sender_password, receiver_email, subject, message, is_html_message: bool = False):
	# Set up the SMTP server
	smtp_server = 'smtp.gmail.com'  # Change it according to your email provider
	smtp_port = 587  # Change it according to your email provider

	# Create a MIME object to represent the email
	msg = MIMEMultipart()
	msg['From'] = sender_email
	msg['To'] = receiver_email
	msg['Subject'] = subject

	# Attach the message to the email
	msg.attach(MIMEText(message, ('html' if is_html_message else 'plain')))

	# Connect to the SMTP server
	server = smtplib.SMTP(smtp_server, smtp_port)
	server.starttls()

	# Login to your email account
	server.login(sender_email, sender_password)

	# Send the email
	server.send_message(msg)

	# Close the connection
	server.quit()

def send_emails_concurrently(sender_email, sender_password, receiver_emails, subject, message_html):
	# List to store threads
	threads = []

	# Send emails to each recipient
	for receiver_email in receiver_emails:
		# Create a thread for each email sending operation
		thread = threading.Thread(target=send_email, args=(sender_email, sender_password, receiver_email, subject, message_html, True))
		threads.append(thread)
		thread.start()

	# Wait for all threads to complete
	for thread in threads:
		thread.join()

def generate_otp_email(otp):
	message_html = f"""
	<!DOCTYPE html>
	<html>
	<head>
		<title>Your OTP for Verification</title>
		<style>
			body {{
				font-family: Arial, sans-serif;
				background-color: #f4f4f4;
				margin: 0;
				padding: 0;
			}}
			.container {{
				max-width: 600px;
				margin: 20px auto;
				padding: 20px;
				background-color: #ffffff;
				border-radius: 10px;
				box-shadow: 0px 0px 10px rgba(0, 0, 0, 0.1);
			}}
			h1 {{
				color: #333333;
				text-align: center;
			}}
			p {{
				color: #666666;
				line-height: 1.6;
			}}
			.otp {{
				font-size: 24px;
				font-weight: bold;
				text-align: center;
				color: #007bff;
				margin: 20px 0;
				padding: 10px;
				background-color: #f0f8ff;
				border-radius: 5px;
			}}
			.note {{
				font-size: 14px;
				color: #999999;
				text-align: center;
				margin-top: 20px;
			}}
		</style>
	</head>
	<body>
		<div class="container">
			<h1>Your One-Time Password (OTP)</h1>
			<p>Hello,</p>
			<p>You have requested a one-time password for verification. Please use the following OTP to complete your action:</p>
			<div class="otp">{otp}</div>
			<p>This OTP is valid for a limited time. Please do not share this OTP with anyone.</p>
			<p>If you didn't request this OTP, please ignore this email or contact our support team if you have any concerns.</p>
			<p class="note">This is an automated message. Please do not reply to this email.</p>
		</div>
	</body>
	</html>
	"""
	return message_html

def get_otp_list(otp_file_path:str=None, id:int=None):
	otp_list = []
	with open(otp_file_path, 'r') as otp_json:
		otp_list = json.load(otp_json)

	if not id:
		return otp_list
	else:
		for otp in otp_list:
			if otp['id'] == id:
				return otp['otp']
	return otp_list

def put_otp_list(otp_file_path:str=None, otp_list:list=None):
	with open(otp_file_path, 'w') as otp_json:
		json.dump(otp_list, otp_json, indent=4)




# Create Bucket function on s3
def create_bucket(bucket_name):
	# create_public_s3_bucket
	"""Create an S3 bucket and configure it for public access
	
	:param bucket_name: Name of the bucket to create
	:return: True if bucket and policy applied successfully, False otherwise
	"""
	# Retrieve AWS credentials and region from environment variables
	aws_region = os.getenv('AWS_REGION')
	aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID')
	aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY')

	# Initialize the S3 client
	s3_client = boto3.client(
		's3',
		region_name=aws_region,
		aws_access_key_id=aws_access_key_id,
		aws_secret_access_key=aws_secret_access_key
	)

	# Define location configuration for bucket creation in specified region
	location = {'LocationConstraint': aws_region}
	
	try:
		# Create the S3 bucket
		s3_client.create_bucket(
			Bucket=bucket_name,
			CreateBucketConfiguration=location
		)
		print(f"Bucket '{bucket_name}' created successfully.")

		# Disable Block Public Access
		s3_client.put_public_access_block(
			Bucket=bucket_name,
			PublicAccessBlockConfiguration={
				'BlockPublicAcls': False,
				'IgnorePublicAcls': False,
				'BlockPublicPolicy': False,
				'RestrictPublicBuckets': False
			}
		)
		print("Public access block configuration disabled.")

		# Apply a bucket policy to make it publicly accessible
		bucket_policy = {
			"Version": "2012-10-17",
			"Statement": [
				{
					"Effect": "Allow",
					"Principal": "*",
					"Action": ["s3:GetObject"],
					"Resource": [f"arn:aws:s3:::{bucket_name}/*"]
				}
			]
		}

		# Convert policy to JSON format and apply it
		s3_client.put_bucket_policy(
			Bucket=bucket_name,
			Policy=json.dumps(bucket_policy)
		)
		print("Bucket policy applied to make the bucket publicly accessible.")

		return bucket_name
	except ClientError as e:
		print(f"Error creating bucket or setting policy: {e}")
		return None


# Create folder function on s3
def create_folder(abs_folder_path):
	# create_nested_folder_in_s3_bucket
	"""Create nested 'folders' in an S3 bucket by creating a zero-byte object with the full folder path
	
	:param bucket_name: The name of the S3 bucket
	:param folder_path: The nested folder path to create (e.g., 'folder1/folder2/folder3/')
	:return: True if folder is created successfully, False otherwise
	"""
	# Retrieve AWS credentials and region from environment variables
	aws_region = os.getenv('AWS_REGION')
	aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID')
	aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY')

	# Initialize the S3 client
	s3_client = boto3.client(
		's3',
		region_name=aws_region,
		aws_access_key_id=aws_access_key_id,
		aws_secret_access_key=aws_secret_access_key
	)

	# Ensure the folder path ends with a forward slash
	bucket_name, *keys = abs_folder_path.strip('/').split("/")
	folder_path = "/".join(keys)
	if not folder_path.endswith('/'):
		folder_path += '/'

	try:
		# Create a zero-byte object with the full nested folder path
		s3_client.put_object(Bucket=bucket_name, Key=folder_path)
		print(f"Nested folder '{folder_path}' created successfully in bucket '{bucket_name}'.")
		return folder_path
	except ClientError as e:
		print(f"Error creating nested folder: {e}")
		return None


# upload object function on s3
def upload_file(s3_destination_path, file_path):
	"""Upload a file to an S3 bucket, set appropriate Content-Type, and make it publicly accessible using a bucket policy
	
	:param bucket_name: The name of the S3 bucket
	:param file_path: The local path to the file to upload
	:param s3_destination_path: The destination path in the bucket (e.g., 'folder1/folder2/filename.txt')
	:return: URL of the uploaded file if successful, else None
	"""
	# Retrieve AWS credentials and region from environment variables
	aws_region = os.getenv('AWS_REGION')
	aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID')
	aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY')

	# Initialize the S3 client
	s3_client = boto3.client(
		's3',
		region_name=aws_region,
		aws_access_key_id=aws_access_key_id,
		aws_secret_access_key=aws_secret_access_key
	)

	# Get the correct Content-Type based on the file extension
	content_type, _ = mimetypes.guess_type(file_path)
	if content_type is None:
		content_type = 'binary/octet-stream'  # Default for unknown file types

	bucket_name, *keys = s3_destination_path.strip('/').split("/")
	folder_path = "/".join(keys)
	if not folder_path.endswith('/'):
		folder_path += '/'

	s3_object_path = os.path.join(folder_path, os.path.split(file_path)[-1])

	try:
		# Upload the file with ContentType set
		s3_client.upload_file(
			Filename=file_path,
			Bucket=bucket_name,
			Key=s3_object_path,
			ExtraArgs={'ContentType': content_type}
		)
		
		# Construct the URL of the uploaded file
		file_url = f"https://{bucket_name}.s3.{aws_region}.amazonaws.com/{s3_object_path}"
		print(f"File '{file_path}' uploaded and is publicly accessible at URL: {file_url}")
		return file_url
	except ClientError as e:
		print(f"Error uploading file: {e}")
		return None


def check_internet(host="8.8.8.8", port=53, timeout=3):
	"""
	Checks if the system has an active internet connection.

	Args:
	- host (str): IP address of the remote server to connect to. Default is Google's DNS.
	- port (int): Port number to use for the connection. Default is 53.
	- timeout (int): Timeout for the connection attempt in seconds.

	Returns:
	- bool: True if connected to the internet, False otherwise.
	"""
	try:
		socket.setdefaulttimeout(timeout)
		socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
		return True
	except socket.error:
		return False



# Derive a valid Fernet key from Django SECRET_KEY
def get_fernet_key(secret_key: str) -> bytes:
	# Use a hashing function to create a consistent 32-byte key
	key = hashlib.sha256(secret_key.encode()).digest()
	return base64.urlsafe_b64encode(key)


def encrypt_message(message: str, key: bytes) -> str:
	fernet = Fernet(key)
	encrypted = fernet.encrypt(message.encode())
	return encrypted.decode()


def decrypt_message(encrypted_message: bytes, key: bytes) -> str:
	fernet = Fernet(key)
	decrypted = fernet.decrypt(encrypted_message).decode()
	return decrypted



# if __name__=="__main__":
	# create_bucket(f'my-test-bucket--{str(uuid.uuid4())}')
	# create_folder('my-test-bucket--874c90b9-5347-4731-9a76-33b90d78db3f/folder1/folder2/')
	# upload_file('my-test-bucket--874c90b9-5347-4731-9a76-33b90d78db3f/folder1/folder2/', 
	# 		 '/home/anurag/personal_repos/SyncHub/frontend/src/assets/dr_abhishek_singh.jpeg')
	# Example usage
	# if check_internet():
	# 	print("Internet is available")
	# else:
	# 	print("No internet connection")
