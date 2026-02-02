import requests
import json

# Test API verify
print("Testing verify API...")
r = requests.post('http://localhost:8000/verify-pdf/', files={'pdf_file': open('test_data/signed_output.pdf', 'rb')})
result = r.json()

print(f"File: {result['filename']}")
print(f"Status: {result['status']}")
print(f"Signature Count: {result['signature_count']}")
print("")

for sig in result['signatures']:
    print(f"Signer: {sig['signer_name']}")
    print(f"Organization: {sig['organization']}")
    print(f"Country: {sig['country']}")
    print(f"Signing Time: {sig['signing_time']}")
    print(f"Public Key Algorithm: {sig['public_key_algorithm']}")
    print(f"Public Key Size: {sig['public_key_size']} bits")
    print(f"Valid: {sig['is_valid']}")
    print(f"Intact: {sig['is_intact']}")
    print("")
    print("Public Key PEM (first 200 chars):")
    print(sig['public_key_pem'][:200])

print("\nTest completed successfully!")
