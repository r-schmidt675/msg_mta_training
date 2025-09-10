import os
import json
import logging
import hdbcli
from hdbcli import dbapi
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

class CloudFoundryService:
    """Utility class for Cloud Foundry service operations"""
    
    @staticmethod
    def get_vcap_services():
        """Get VCAP_SERVICES from environment for Cloud Foundry deployment"""
        vcap_services = os.getenv('VCAP_SERVICES')
        if vcap_services:
            return json.loads(vcap_services)
        return None

class DatabaseService:
    """Database connection and operations service"""
    
    @staticmethod
    def get_hana_credentials():
        """Get HANA credentials from VCAP_SERVICES"""
        vcap = CloudFoundryService.get_vcap_services()
        
        if vcap and 'hana' in vcap:
            # Running in Cloud Foundry
            hana_service = vcap['hana'][0]
            credentials = hana_service['credentials'] 
            return {
                'host': credentials['host'],
                'port': credentials['port'],
                'user': credentials['user'],
                'password': credentials['password'],
                'schema': credentials.get('schema', credentials.get('database'))
            }
        else:
            # Local development - get from .env
            return {
                'host': os.getenv('HANA_HOST'),
                'port': int(os.getenv('HANA_PORT', 443)),
                'user': os.getenv('HANA_USER'),
                'password': os.getenv('HANA_PASSWORD'),
                'schema': os.getenv('HANA_SCHEMA')
            }

    @staticmethod
    def get_connection():
        """Create and return a HANA database connection"""
        try:
            creds = DatabaseService.get_hana_credentials()
            
            connection_params = {
                'address': creds['host'],
                'port': creds['port'],
                'user': creds['user'],
                'password': creds['password'],
                'encrypt': True,
                'sslValidateCertificate': os.getenv('CERT_MODE', 'auto') == 'strict'
            }
            
            conn = dbapi.connect(**connection_params)
            
            # Set schema
            if creds['schema']:
                cursor = conn.cursor()
                cursor.execute(f"SET SCHEMA {creds['schema']}")
                cursor.close()
                
            return conn
        except Exception as e:
            logger.error(f"Database connection failed: {str(e)}")
            raise

class OpenAIService:
    """OpenAI API service operations"""
    
    @staticmethod
    def get_client():
        """Initialize OpenAI client with API key from environment"""
        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise ValueError("Please set OPENAI_API_KEY in .env file")
        
        return OpenAI(api_key=api_key)

class AssistantService:
    """Assistant-related database operations"""
    
    @staticmethod
    def insert_to_db(assistant_data):
        """Insert assistant data into HANA database"""
        conn = DatabaseService.get_connection()
        try:
            cursor = conn.cursor()
            
            query = """
                INSERT INTO ASSISTANTS (
                    ASSISTANT_ID,
                    OPENAI_ASSISTANT_ID,
                    NAME,
                    DESCRIPTION,
                    MODEL,
                    INSTRUCTIONS,
                    TOOLS,
                    CREATED_AT,
                    UPDATED_AT,
                    IS_ACTIVE
                ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, ?)
            """
            
            params = [
                assistant_data['assistant_id'],
                assistant_data['openai_assistant_id'],
                assistant_data['name'],
                assistant_data.get('description', ''),
                assistant_data.get('model', 'gpt-4-turbo-preview'),
                assistant_data.get('instructions', ''),
                json.dumps(assistant_data.get('tools', [])),
                True
            ]
            
            cursor.execute(query, params)
            conn.commit()
            cursor.close()
            conn.close()
            
            logger.info(f"Assistant {assistant_data['assistant_id']} inserted into database")
            return True
            
        except Exception as e:
            logger.error(f"Failed to insert assistant into database: {str(e)}")
            conn.rollback()
            conn.close()
            raise

class ConversationService:
    """Conversation and message database operations"""
    
    @staticmethod
    def create_conversation(conversation_data):
        """Create a new conversation in the database"""
        conn = DatabaseService.get_connection()
        try:
            cursor = conn.cursor()
            
            query = """
                INSERT INTO CONVERSATIONS (
                    CONVERSATION_ID,
                    THREAD_ID,
                    USER_ID,
                    ASSISTANT_ID,
                    CREATED_AT,
                    UPDATED_AT
                ) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """
            
            params = [
                conversation_data['conversation_id'],
                conversation_data['openai_thread_id'],
                conversation_data['user_id'],
                conversation_data['assistant_id']
            ]
            
            cursor.execute(query, params)
            conn.commit()
            cursor.close()
            conn.close()
            
            logger.info(f"Conversation {conversation_data['conversation_id']} created")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create conversation: {str(e)}")
            conn.rollback()
            conn.close()
            raise
    
    @staticmethod
    def get_conversation_by_thread(thread_id, user_id):
        """Get conversation by OpenAI thread ID and user ID"""
        conn = DatabaseService.get_connection()
        try:
            cursor = conn.cursor()
            
            query = """
                SELECT 
                    CONVERSATION_ID,
                    THREAD_ID,
                    USER_ID,
                    ASSISTANT_ID,
                    CREATED_AT,
                    UPDATED_AT
                FROM CONVERSATIONS
                WHERE THREAD_ID = ? AND USER_ID = ?
            """
            
            cursor.execute(query, [thread_id, user_id])
            columns = [desc[0].lower() for desc in cursor.description]
            row = cursor.fetchone()
            
            cursor.close()
            conn.close()
            
            if row:
                return dict(zip(columns, row))
            return None
            
        except Exception as e:
            logger.error(f"Failed to get conversation: {str(e)}")
            conn.close()
            raise
    
    @staticmethod
    def store_message(message_data):
        """Store a message in the database"""
        conn = DatabaseService.get_connection()
        try:
            cursor = conn.cursor()
            
            query = """
                INSERT INTO MESSAGES (
                    MESSAGE_ID,
                    CONVERSATION_ID,
                    OPENAI_THREAD_ID,
                    CONTENT,
                    CREATED_AT
                ) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """
            
            params = [
                message_data['message_id'],
                message_data['conversation_id'],
                message_data['openai_thread_id'],
                message_data['content']
            ]
            
            cursor.execute(query, params)
            conn.commit()
            cursor.close()
            conn.close()
            
            logger.info(f"Message {message_data['message_id']} stored")
            return True
            
        except Exception as e:
            logger.error(f"Failed to store message: {str(e)}")
            conn.rollback()
            conn.close()
            raise