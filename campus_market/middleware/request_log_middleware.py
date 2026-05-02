import time
import logging
from datetime import datetime

logger = logging.getLogger('requests')

class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        start_time = time.time()
        request_data = self._extract_request_data(request)
        
        try:
            response = self.get_response(request)
            
            response_time = time.time() - start_time
            self._log_request(request_data, response, response_time)
            
            return response
            
        except Exception as e:
            response_time = time.time() - start_time
            self._log_error(request_data, e, response_time)
            raise
    
    def _extract_request_data(self, request):
        return {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'method': request.method,
            'path': request.path,
            'full_path': request.get_full_path(),
            'ip': self._get_client_ip(request),
            'user_agent': request.META.get('HTTP_USER_AGENT', ''),
            'referer': request.META.get('HTTP_REFERER', ''),
            'user': request.user.username if request.user.is_authenticated else 'Anonymous',
            'content_type': request.META.get('CONTENT_TYPE', ''),
            'content_length': request.META.get('CONTENT_LENGTH', 0),
        }
    
    def _log_request(self, request_data, response, response_time):
        status_code = response.status_code
        content_length = len(response.content) if hasattr(response, 'content') else 0
        
        log_message = (
            f"[{request_data['timestamp']}] "
            f"{request_data['method']} "
            f"{request_data['path']} "
            f"Status: {status_code} "
            f"Time: {response_time:.3f}s "
            f"User: {request_data['user']} "
            f"IP: {request_data['ip']} "
            f"Content-Length: {content_length}"
        )
        
        if status_code >= 500:
            logger.error(log_message)
        elif status_code >= 400:
            logger.warning(log_message)
        else:
            logger.info(log_message)
        
        if status_code >= 400:
            logger.debug(
                f"Request details: {request_data['full_path']} | "
                f"Referer: {request_data['referer']} | "
                f"User-Agent: {request_data['user_agent'][:200]}"
            )
    
    def _log_error(self, request_data, exception, response_time):
        log_message = (
            f"[{request_data['timestamp']}] "
            f"{request_data['method']} "
            f"{request_data['path']} "
            f"EXCEPTION: {str(exception)[:200]} "
            f"Time: {response_time:.3f}s "
            f"User: {request_data['user']} "
            f"IP: {request_data['ip']}"
        )
        
        logger.error(log_message, exc_info=True)
    
    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR', '')
        return ip
