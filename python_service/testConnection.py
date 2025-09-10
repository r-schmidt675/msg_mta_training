import logging
from flask import jsonify
from lib import DatabaseService

logger = logging.getLogger(__name__)

def test_connection():
    """Test database connection"""
    try:
        conn = DatabaseService.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT CURRENT_TIMESTAMP FROM DUMMY")
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'message': 'Database connection successful',
            'timestamp': str(result[0])
        })
    except Exception as e:
        logger.error(f"Connection test failed: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500