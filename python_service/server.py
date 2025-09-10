import os
import json
import logging
from functools import wraps
from flask import Flask, request, jsonify, redirect
from flask_cors import CORS
from dotenv import load_dotenv
from sap import xssec
from cfenv import AppEnv

# Import the route functions
from assistants import create_assistant, list_assistants, get_assistant, delete_assistant, create_thread, chat_with_assistant
from testConnection import test_connection

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.DEBUG if os.getenv('DEBUG') == 'true' else logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

def get_vcap_services():
    """Get VCAP_SERVICES from environment for Cloud Foundry deployment"""
    vcap_services = os.getenv('VCAP_SERVICES')
    if vcap_services:
        return json.loads(vcap_services)
    return None

def get_uaa_service():
    """Get UAA service configuration from environment"""
    try:
        env = AppEnv()
        uaa_service = env.get_service(label='xsuaa')
        if uaa_service:
            return uaa_service.credentials
    except:
        pass
    
    # Fallback to VCAP_SERVICES
    vcap = get_vcap_services()
    if vcap and 'xsuaa' in vcap:
        return vcap['xsuaa'][0]['credentials']
    
    # Local development - return None (authentication will be skipped)
    logger.warning("No XSUAA service found - authentication will be disabled")
    return None

# Initialize UAA credentials
uaa_credentials = get_uaa_service()

def requires_auth():
    """Decorator to require authentication and optionally check scope"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Skip authentication in local development if no UAA service
            if not uaa_credentials:
                logger.warning("Authentication skipped - no UAA service configured")
                return f(*args, **kwargs)
            
            # Get the authorization header
            auth_header = request.headers.get('Authorization')
            if not auth_header:
                # Redirect to approuter URL
                approuter_url = "https://84de4f7etrial-dev-approuter.cfapps.us10-001.hana.ondemand.com"
                return redirect(f"{approuter_url}{request.path}")  
            
            # Extract the token (remove 'Bearer ' prefix)
            try:
                token = auth_header.split(' ')[1] if ' ' in auth_header else auth_header
            except IndexError:
                return jsonify({'status': 'error', 'message': 'Invalid authorization header format'}), 401
            
            # Validate the token
            try:
                security_context = xssec.create_security_context(token, uaa_credentials)
                
                # Add security context to request for use in the endpoint
                request.security_context = security_context
                
            except Exception as e:
                logger.error(f"Authentication failed: {str(e)}")
                return jsonify({'status': 'error', 'message': 'Authentication failed'}), 401
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Register routes
@app.route('/api/test-connection')
@requires_auth()
def test_connection_route():
    return test_connection()

@app.route('/api/assistants', methods=['POST'])
@requires_auth()
def create_assistant_route():
    return create_assistant()

@app.route('/api/assistants', methods=['GET'])
@requires_auth()
def list_assistants_route():
    return list_assistants()

@app.route('/api/assistants/<assistant_id>', methods=['GET'])
@requires_auth()
def get_assistant_route(assistant_id):
    return get_assistant(assistant_id)

@app.route('/api/assistants/<assistant_id>', methods=['DELETE'])
@requires_auth()
def delete_assistant_route(assistant_id):
    return delete_assistant(assistant_id)

@app.route('/api/threads', methods=['POST'])
@requires_auth()
def create_thread_route():
    return create_thread()

@app.route('/api/chat', methods=['POST'])
@requires_auth()
def chat_route():
    return chat_with_assistant()

@app.errorhandler(404)
def not_found(error):
    return jsonify({'status': 'error', 'message': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'status': 'error', 'message': 'Internal server error'}), 500

if __name__ == '__main__':
    port = int(os.getenv('PORT', 3000))
    app.run(host='0.0.0.0', port=port, debug=os.getenv('DEBUG') == 'true')