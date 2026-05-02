import re
import logging
from django.http import HttpResponseForbidden
from django.urls import resolve
from django.conf import settings

logger = logging.getLogger(__name__)

SUSPICIOUS_PATTERNS = [
    re.compile(r'<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>', re.IGNORECASE),
    re.compile(r'javascript:', re.IGNORECASE),
    re.compile(r'on\w+\s*=', re.IGNORECASE),
    re.compile(r'data:\s*text/html', re.IGNORECASE),
    re.compile(r'vbscript:', re.IGNORECASE),
    re.compile(r'(?:union\s+select|insert\s+into|delete\s+from|drop\s+table|update\s+.*\s+set)', re.IGNORECASE),
    re.compile(r'(?:exec\s*\(|execute\s*\(|sp_executesql)', re.IGNORECASE),
    re.compile(r'(?:--\s*$|;\s*--|;\s*#)', re.IGNORECASE),
    re.compile(r'(?:OR\s+1\s*=\s*1|AND\s+1\s*=\s*1)', re.IGNORECASE),
    re.compile(r'(?:\.\.\/|\.\.\\)', re.IGNORECASE),
    re.compile(r'(?:\/etc\/passwd|\/proc\/self\/environ|C:\\\\|cmd\.exe)', re.IGNORECASE),
]

ADMIN_PATHS = [
    '/management/',
    '/admin/',
]

SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS', 'TRACE']

class SecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        response = self._process_request(request)
        if response:
            return response
        
        response = self.get_response(request)
        
        response = self._process_response(request, response)
        
        return response
    
    def _process_request(self, request):
        self._log_request_info(request)
        
        if self._check_suspicious_input(request):
            return HttpResponseForbidden('Forbidden: Suspicious activity detected')
        
        if self._check_admin_access(request):
            return HttpResponseForbidden('Forbidden: Admin access denied')
        
        if self._check_unsafe_methods(request):
            return HttpResponseForbidden('Forbidden: Invalid request method')
        
        return None
    
    def _process_response(self, request, response):
        if not response.has_header('X-Content-Type-Options'):
            response['X-Content-Type-Options'] = 'nosniff'
        
        if not response.has_header('X-Frame-Options'):
            response['X-Frame-Options'] = 'DENY'
        
        if not response.has_header('X-XSS-Protection'):
            response['X-XSS-Protection'] = '1; mode=block'
        
        if not settings.DEBUG and not response.has_header('Strict-Transport-Security'):
            response['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        
        if not response.has_header('Referrer-Policy'):
            response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        csp_parts = [
            "default-src 'self'",
            "script-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdnjs.cloudflare.com",
            "style-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdnjs.cloudflare.com fonts.googleapis.com",
            "font-src 'self' fonts.gstatic.com",
            "img-src 'self' data: blob:",
            "connect-src 'self'",
            "frame-ancestors 'none'",
            "base-uri 'self'",
            "form-action 'self'",
        ]
        if not response.has_header('Content-Security-Policy') and not settings.DEBUG:
            response['Content-Security-Policy'] = '; '.join(csp_parts)
        
        return response
    
    def _log_request_info(self, request):
        client_ip = self._get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')
        referrer = request.META.get('HTTP_REFERER', '')
        
        logger.debug(
            f"Request: {request.method} {request.path} | "
            f"IP: {client_ip} | "
            f"User: {request.user if request.user.is_authenticated else 'Anonymous'} | "
            f"User-Agent: {user_agent[:100] if len(user_agent) > 100 else user_agent}"
        )
    
    def _check_suspicious_input(self, request):
        client_ip = self._get_client_ip(request)
        
        for pattern in SUSPICIOUS_PATTERNS:
            for key, value in request.GET.items():
                if pattern.search(value):
                    logger.warning(
                        f"Suspicious GET parameter detected: {key}={value[:50]} | "
                        f"IP: {client_ip} | Path: {request.path}"
                    )
                    return True
            
            for key, value in request.POST.items():
                if pattern.search(value):
                    logger.warning(
                        f"Suspicious POST parameter detected: {key}={value[:50]} | "
                        f"IP: {client_ip} | Path: {request.path}"
                    )
                    return True
            
            for key, value in request.META.items():
                if isinstance(value, str) and pattern.search(value):
                    logger.warning(
                        f"Suspicious header detected: {key}={value[:50]} | "
                        f"IP: {client_ip} | Path: {request.path}"
                    )
        
        return False
    
    def _check_admin_access(self, request):
        path = request.path
        client_ip = self._get_client_ip(request)
        
        for admin_path in ADMIN_PATHS:
            if path.startswith(admin_path):
                if not request.user.is_authenticated:
                    logger.warning(
                        f"Unauthenticated user attempted to access admin path: {path} | "
                        f"IP: {client_ip}"
                    )
                    return True
                
                if not (request.user.is_staff or request.user.is_superuser):
                    logger.warning(
                        f"Non-admin user {request.user.username} attempted to access admin path: {path} | "
                        f"IP: {client_ip}"
                    )
                    return True
                
                logger.info(
                    f"Admin user {request.user.username} accessed admin path: {path} | "
                    f"IP: {client_ip}"
                )
        
        return False
    
    def _check_unsafe_methods(self, request):
        method = request.method
        path = request.path
        client_ip = self._get_client_ip(request)
        
        if method not in ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS', 'TRACE']:
            logger.warning(
                f"Invalid HTTP method: {method} | "
                f"Path: {path} | IP: {client_ip}"
            )
            return True
        
        return False
    
    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR', '')
        return ip
    
    def process_exception(self, request, exception):
        client_ip = self._get_client_ip(request)
        logger.error(
            f"Exception caught: {str(exception)[:200]} | "
            f"Path: {request.path} | "
            f"Method: {request.method} | "
            f"User: {request.user if request.user.is_authenticated else 'Anonymous'} | "
            f"IP: {client_ip}",
            exc_info=True
        )
        return None
