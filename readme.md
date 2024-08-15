# SyncHub

A dew computing based project that provides edge devices, local storage and compute services offline and near to source making it very fast. When the project find internet, It syncs the local changes and storage to AWS S3 cloud storage. Its api's could be used by any device connected to the WLAN and this project also provides seperate dashboard service to the user for uploading files and do manual computation.


## Installation
>Note: If in doubt, reach out.
1. `git clone https://github.com/Anurag9689/SyncHub.git` and enter your github creds.
2. `cd SyncHub`
3. `python3 -m venv env` OR `python -m venv env` 
4. for linux: `source env/bin/activate` OR for windows: `. .\env\Scripts\Activate`
5. `pip install -r requirements.txt`
6. for linux : `cp .env.sample .env` OR for windows: copy .env.sample contents and paste into .env newly created file.
7. Fill out `.env` file by asking for `.env` file's creds.
8. `python3 main.py` or `python main.py`


### Postman collection for API testing
1. Download API collection and import it in your postman: https://synchub.s3.ap-south-1.amazonaws.com/SyncHub.postman_collection.json


### Instructions for collaboraters
1. Please use a seperate feature branch and push that branch.
2. Whenever you open the project, rebase your feature branch with the default branch master or main.
3. if any doubt or issue, Ask for help.


#### Idea Description
```
SyncHub - Implementing a minimal example of dew computing

# kiss - keep it simple stupid

1. Let user gets authenticated 
	- login
		- username or email
		- password
	- register
		- username
		- email
		- password 1
		- password 2
		- backup_question
		- backup_answer
	- need confirmation of otp from the user
		- need otp to register user and generate a token
	- forgot password
		- get email
		- choose question
		- enter answer
			- if all matches
				- let password reset
			- if email not matches
				- user do not exist
			- if question not matches
				- wrong question
			- if answer not matches
				- wrong answer				
			- if password1 == password2 
				- reset password to password1
			- else
				- password1 not matches with password2


2. show a dashboard of services to the user
	- storage service (It should be synced with AWS S3 when online)
		- able to create buckets (Sync process - create this bucket on aws also)
			- EVERYTHING IS AN OBJECT (we'll record this in our database - syncd flag)
			- user can create folders (Sync process - create folder)
			- user can create databases (Sync p - upload database)
			- user can put any type of file in the choosen bucket (Sync p - upload file)
			- user should be able to open & run a
				- image
				- video
				- audio
				- database

				
	- compute service
		- NEXT SET OF FEATURES

``