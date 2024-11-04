# utils.py
import pytz
import json
import smtplib
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


# Initialize IST timezone
IST = pytz.timezone('Asia/Kolkata')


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
