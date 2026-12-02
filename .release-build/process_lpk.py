import hashlib
import json
META = hashlib.md5(b"config.mlve").hexdigest()

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def decrypt(seed, data):
    key = 0
    for char in seed:
        key = (key * 31 + ord(char)) & 0xffffffff
    stream = bytearray()
    for _ in range(1024):
        key = ((2531011 + 214013 * key) >> 16) & 65535
        stream.append(key & 255)
    # The source cipher restarts every 1024 bytes. Integer XOR avoids a Python
    # byte loop over the multi-gigabyte texture collection.
    mask = (bytes(stream) * (len(data) // 1024 + 1))[:len(data)]
    return (int.from_bytes(data, 'little') ^ int.from_bytes(mask, 'little')).to_bytes(len(data), 'little')

def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)

def schema(model):
    c3 = 'FileReferences' in model
    refs = model['FileReferences'] if c3 else model
    return c3, refs, refs.get('Motions' if c3 else 'motions', {})

def model_id(model):
    return model.get('Options', model.get('options', {})).get('Id', model.get('options', {}).get('id', ''))