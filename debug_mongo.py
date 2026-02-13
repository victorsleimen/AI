from pymongo import MongoClient
from urllib.parse import quote_plus
import sys

MONGO_HOST = '162.19.122.71'
MONGO_PORT = 8217
MONGO_DB_NAME = 'api_data_new'
MONGO_USERNAME = 'admin'
MONGO_PASSWORD = 'foWNONonwOFNIWO2846394859347'
MONGO_AUTH_DB = 'admin'
MONGO_AUTH_MECHANISM = 'SCRAM-SHA-1'

try:
    mongo_uri = (
        f"mongodb://{MONGO_USERNAME}:{quote_plus(MONGO_PASSWORD)}"
        f"@{MONGO_HOST}:{MONGO_PORT}/{MONGO_DB_NAME}"
        f"?authSource={MONGO_AUTH_DB}&authMechanism={MONGO_AUTH_MECHANISM}"
    )
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=10000)
    # Test connection
    client.admin.command('ping')
    print("Connected to MongoDB successfully!")
    
    db = client.get_database()
    print(f"Database: {db.name}")
    
    # List collections
    collections = db.list_collection_names()
    print(f"Collections: {collections}")
    
    # Check each collection
    for coll_name in collections:
        collection = db[coll_name]
        count = collection.count_documents({})
        print(f"\nCollection '{coll_name}': {count} documents")
        
        if count > 0:
            # Get sample document
            sample = collection.find_one({})
            print(f"Sample document keys: {list(sample.keys())}")
            print(f"Sample document: {sample}")
            
            # Check for link/device related fields
            for key in sample.keys():
                if 'id' in key.lower() or 'channel' in key.lower():
                    val = sample.get(key)
                    print(f"  {key}: {val} (type: {type(val).__name__})")
    
    client.close()
    print("\nDebug completed!")
    
except Exception as e:
    print(f"Error: {e}", file=sys.stderr)
    import traceback
    traceback.print_exc()
