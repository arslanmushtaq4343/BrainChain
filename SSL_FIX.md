# SSL Certificate Error Fix

## Problem
You're seeing SSL certificate verification errors like:
```
Handshake failed with error SSL_ERROR_SSL
error:1000007d:SSL routines:OPENSSL_internal:CERTIFICATE_VERIFY_FAILED: self signed certificate in certificate chain
```

This typically happens when:
1. There's a corporate proxy/firewall intercepting HTTPS traffic
2. The system's SSL certificates are outdated
3. Network SSL configuration issues

## Solution

### Option 1: Fix SSL Certificates (Recommended)
1. Update your system's CA certificates bundle
2. On Windows, update certificates through Windows Update
3. Ensure Python has access to system certificates

### Option 2: Disable SSL Verification (Development Only)
For development/testing purposes only, you can disable SSL verification by setting an environment variable:

**Windows PowerShell:**
```powershell
$env:SSL_VERIFY="false"
```

**Windows Command Prompt:**
```cmd
set SSL_VERIFY=false
```

**Linux/Mac:**
```bash
export SSL_VERIFY=false
```

**Or add to your .env file:**
```
SSL_VERIFY=false
```

**Warning:** This disables SSL certificate verification, which is a security risk. Only use this in development environments behind a trusted firewall.

### Option 3: Use Custom Certificate Bundle
If you have a custom certificate bundle:

1. Set the path to your certificate bundle:
```bash
export REQUESTS_CA_BUNDLE=/path/to/certificate.pem
export CURL_CA_BUNDLE=/path/to/certificate.pem
```

2. Or update the code to use certifi (already configured):
The code now uses certifi by default, which should help with most certificate issues.

## After Making Changes
Restart your Flask application for the changes to take effect.

