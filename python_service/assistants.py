import json
import logging
import uuid
import jwt
from flask import request, jsonify
from lib import DatabaseService, OpenAIService, AssistantService, ConversationService

logger = logging.getLogger(__name__)

def create_assistant():
    """Create a new OpenAI assistant and store in database"""
    try:
        # Get request data
        data = request.get_json()
        if not data:
            return jsonify({'status': 'error', 'message': 'No data provided'}), 400
        
        # Validate required fields
        if 'name' not in data:
            return jsonify({'status': 'error', 'message': 'Assistant name is required'}), 400
        
        # Initialize OpenAI client
        try:
            client = OpenAIService.get_client()
        except Exception as e:
            logger.error(f"Failed to initialize OpenAI client: {str(e)}")
            return jsonify({'status': 'error', 'message': f'OpenAI client initialization failed: {str(e)}'}), 500
        
        # Prepare assistant configuration
        assistant_config = {
            'name': data['name'],
            'model': data.get('model', 'gpt-4-turbo-preview'),
            'instructions': data.get('instructions', 'You are a helpful assistant.'),
        }
        
        # Add description only if provided
        if 'description' in data and data['description']:
            assistant_config['description'] = data['description']
                
        # Add tools if provided
        if 'tools' in data:
            assistant_config['tools'] = data['tools']
        else:
            # Default tools
            assistant_config['tools'] = [{"type": "code_interpreter"}]
        
        # Create assistant in OpenAI
        try:
            assistant = client.beta.assistants.create(**assistant_config)
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            return jsonify({'status': 'error', 'message': f'Failed to create assistant in OpenAI: {str(e)}'}), 500
        
        # Generate internal ID
        internal_id = str(uuid.uuid4())
        
        # Dictionary for DB insert
        db_data = {
            'assistant_id': internal_id,
            'openai_assistant_id': assistant.id,
            'name': assistant.name,
            'description': data.get('description', ''),
            'model': assistant.model,
            'instructions': assistant.instructions,
            'tools': assistant_config['tools']
        }
        
        # Insert into database
        AssistantService.insert_to_db(db_data)
                
        return jsonify({
            'status': 'success',
            'message': 'Assistant created successfully',
            'data': {
                'assistant_id': internal_id,
                'openai_assistant_id': assistant.id,
                'name': assistant.name,
                'model': assistant.model
            }
        }), 201        
    except Exception as e:
        logger.error(f"Failed to create assistant: {str(e)}")
        return jsonify({'status': 'error', 'message': f'Failed to create assistant: {str(e)}'}), 500

def list_assistants():
    """List all assistants from database"""
    try:
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        
        # Query all active assistants
        query = """
            SELECT 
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
            FROM ASSISTANTS
            WHERE IS_ACTIVE = true
            ORDER BY CREATED_AT DESC
        """
        
        cursor.execute(query)
        columns = [desc[0] for desc in cursor.description]
        results = []
        
        for row in cursor.fetchall():
            assistant = dict(zip(columns, row))
            # Parse tools JSON
            if assistant.get('TOOLS'):
                try:
                    assistant['TOOLS'] = json.loads(assistant['TOOLS'])
                except:
                    assistant['TOOLS'] = []
            results.append(assistant)
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'count': len(results),
            'data': results
        })
        
    except Exception as e:
        logger.error(f"Failed to list assistants: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

def get_assistant(assistant_id):
    """Get a specific assistant by ID"""
    try:
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        
        # Query specific assistant
        query = """
            SELECT 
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
            FROM ASSISTANTS
            WHERE ASSISTANT_ID = ?
        """
        
        cursor.execute(query, [assistant_id])
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        
        if not row:
            cursor.close()
            conn.close()
            return jsonify({'status': 'error', 'message': 'Assistant not found'}), 404
        
        assistant = dict(zip(columns, row))
        # Parse tools JSON
        if assistant.get('TOOLS'):
            try:
                assistant['TOOLS'] = json.loads(assistant['TOOLS'])
            except:
                assistant['TOOLS'] = []
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'data': assistant
        })
        
    except Exception as e:
        logger.error(f"Failed to get assistant: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

def delete_assistant(assistant_id):
    """Soft delete an assistant (mark as inactive)"""
    try:
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        
        # Update assistant to inactive
        query = """
            UPDATE ASSISTANTS 
            SET IS_ACTIVE = FALSE, 
                UPDATED_AT = CURRENT_TIMESTAMP
            WHERE ASSISTANT_ID = ?
        """
        
        cursor.execute(query, [assistant_id])
        
        if cursor.rowcount == 0:
            cursor.close()
            conn.close()
            return jsonify({'status': 'error', 'message': 'Assistant not found'}), 404
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'message': 'Assistant deleted successfully'
        })
        
    except Exception as e:
        logger.error(f"Failed to delete assistant: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

def get_current_user():
    """Extract user from JWT token"""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        # For local development, return a default user
        return "local.user@development.com"
    
    token = auth_header.split(" ")[1]
    
    # Decode without validation (XSUAA already validated it)
    decoded = jwt.decode(token, options={"verify_signature": False})
    
    return decoded.get("user_name")

def create_thread():
    """Create a new thread for an assistant"""
    try:
        # Get request data
        data = request.get_json()
        if not data or 'assistant_id' not in data:
            return jsonify({'status': 'error', 'message': 'assistant_id is required'}), 400
        
        assistant_id = data['assistant_id']
        
        # Get OpenAI assistant ID from database
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        
        query = "SELECT OPENAI_ASSISTANT_ID FROM ASSISTANTS WHERE ASSISTANT_ID = ? AND IS_ACTIVE = true"
        cursor.execute(query, [assistant_id])
        result = cursor.fetchone()
        
        if not result:
            cursor.close()
            conn.close()
            return jsonify({'status': 'error', 'message': 'Assistant not found'}), 404
        
        openai_assistant_id = result[0]
        cursor.close()
        conn.close()
        
        # Create thread in OpenAI
        client = OpenAIService.get_client()
        thread = client.beta.threads.create()
        
        # Get current user
        user_id = get_current_user()
        if not user_id:
            return jsonify({'status': 'error', 'message': 'User not authenticated'}), 401
        
        # Store thread in database
        conversation_id = str(uuid.uuid4())
        conversation_data = {
            'conversation_id': conversation_id,
            'assistant_id': assistant_id,
            'openai_thread_id': thread.id,
            'user_id': user_id
        }
        
        ConversationService.create_conversation(conversation_data)
        
        return jsonify({
            'status': 'success',
            'message': 'Thread created successfully',
            'data': {
                'conversation_id': conversation_id,
                'thread_id': thread.id,
                'assistant_id': assistant_id
            }
        }), 201
        
    except Exception as e:
        logger.error(f"Failed to create thread: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

def chat_with_assistant():
    """Chat with an assistant"""
    try:
        # Get request data
        data = request.get_json()
        if not data:
            return jsonify({'status': 'error', 'message': 'No data provided'}), 400
        
        # Validate required fields
        required_fields = ['assistant_id', 'thread_id', 'message']
        for field in required_fields:
            if field not in data:
                return jsonify({'status': 'error', 'message': f'{field} is required'}), 400
        
        assistant_id = data['assistant_id']
        thread_id = data['thread_id']
        user_message = data['message']
        
        # Get current user
        user_id = get_current_user()
        if not user_id:
            return jsonify({'status': 'error', 'message': 'User not authenticated'}), 401
        
        # Verify thread belongs to user
        conversation = ConversationService.get_conversation_by_thread(thread_id, user_id)
        if not conversation:
            return jsonify({'status': 'error', 'message': 'Thread not found or access denied'}), 404
        
        # Get OpenAI assistant ID
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        
        query = "SELECT OPENAI_ASSISTANT_ID FROM ASSISTANTS WHERE ASSISTANT_ID = ? AND IS_ACTIVE = true"
        cursor.execute(query, [assistant_id])
        result = cursor.fetchone()
        
        if not result:
            cursor.close()
            conn.close()
            return jsonify({'status': 'error', 'message': 'Assistant not found'}), 404
        
        openai_assistant_id = result[0]
        cursor.close()
        conn.close()
        
        # Initialize OpenAI client
        client = OpenAIService.get_client()
        
        # Add message to thread
        message = client.beta.threads.messages.create(
            thread_id=thread_id,
            role="user",
            content=user_message
        )
        
        # Store user message in database
        user_message_id = str(uuid.uuid4())
        ConversationService.store_message({
            'message_id': user_message_id,
            'conversation_id': conversation['conversation_id'],
            'openai_thread_id': thread_id,
            'content': user_message
        })
        
        # Create and run the assistant
        run = client.beta.threads.runs.create(
            thread_id=thread_id,
            assistant_id=openai_assistant_id
        )
        
        # Wait for completion
        while run.status in ['queued', 'in_progress']:
            run = client.beta.threads.runs.retrieve(
                thread_id=thread_id,
                run_id=run.id
            )
        
        if run.status == 'completed':
            # Get the assistant's response
            messages = client.beta.threads.messages.list(
                thread_id=thread_id,
                order='desc',
                limit=1
            )
            
            assistant_message = messages.data[0]
            assistant_content = assistant_message.content[0].text.value
            
            # Store assistant message in database
            assistant_message_id = str(uuid.uuid4())
            ConversationService.store_message({
                'message_id': assistant_message_id,
                'conversation_id': conversation['conversation_id'],
                'openai_thread_id': thread_id,
                'content': assistant_content
            })
            
            return jsonify({
                'status': 'success',
                'data': {
                    'message': assistant_content,
                    'thread_id': thread_id,
                    'run_id': run.id
                }
            })
        else:
            return jsonify({
                'status': 'error',
                'message': f'Run failed with status: {run.status}'
            }), 500
            
    except Exception as e:
        logger.error(f"Failed to chat with assistant: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500