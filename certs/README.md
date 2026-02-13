# SSL/TLS Certificates Directory

This directory stores SSL/TLS certificates for secure API connections.

## Directory Structure

```
certs/
├── README.md           # This file
├── ca/                 # Certificate Authority bundles
│   └── ca-bundle.crt   # CA certificate bundle
├── client/             # Client certificates (for mTLS)
│   ├── client.crt      # Client certificate
│   └── client.key      # Client private key
└── server/             # Server certificates (if running HTTPS server)
    ├── server.crt      # Server certificate
    └── server.key      # Server private key
```

## Usage

### 1. CA Certificate Bundle

If the API server uses a custom CA or self-signed certificate, place the CA bundle here:

```
certs/ca/ca-bundle.crt
```

Update your `.env`:
```
SSL_CA_BUNDLE_PATH=certs/ca/ca-bundle.crt
```

### 2. Client Certificates (mTLS)

If the API requires mutual TLS authentication:

```
certs/client/client.crt
certs/client/client.key
```

Update your `.env`:
```
SSL_CERT_PATH=certs/client/client.crt
SSL_KEY_PATH=certs/client/client.key
```

### 3. Disable SSL Verification (Development Only)

For development with self-signed certificates, you can disable verification:

```
SSL_VERIFY=False
```

**WARNING**: Never disable SSL verification in production!

## Security Best Practices

1. **Never commit certificate files to version control**
   - All `.crt`, `.key`, `.pem`, and `.p12` files are excluded via `.gitignore`

2. **File Permissions**
   - Private keys (`.key` files) should have restricted permissions:
     ```bash
     chmod 600 certs/client/client.key
     ```

3. **Certificate Rotation**
   - Set up monitoring for certificate expiration
   - Rotate certificates before they expire

4. **Environment-Specific Certificates**
   - Use different certificates for development, staging, and production
   - Store production certificates in a secure secrets manager

## File Formats Supported

- `.crt` - Certificate file (PEM or DER format)
- `.key` - Private key file (PEM format)
- `.pem` - PEM format (can contain both certificate and key)
- `.p12` / `.pfx` - PKCS#12 format (binary, password-protected)

## Converting Certificate Formats

### Convert P12 to PEM
```bash
openssl pkcs12 -in certificate.p12 -out certificate.pem -nodes
```

### Extract certificate and key from PEM
```bash
# Extract certificate
openssl x509 -in combined.pem -out certificate.crt

# Extract private key
openssl rsa -in combined.pem -out private.key
```
