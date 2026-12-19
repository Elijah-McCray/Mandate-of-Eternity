"""Read bounded, versioned JSON content for data-only game extensions."""

import json
from pathlib import Path


def unique_object(pairs):
    """
     * Unique object.
     *
     * Parameters: pairs.
    """
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError(f'Duplicate content pack field {key!r}.')
        result[key]=value
    return result


def read(path, collection):
    """
     * Read.
     *
     * Parameters: path, collection.
    """
    source=Path(path).expanduser().resolve()
    with source.open('rb') as stream:
        data=stream.read(65537)
    if len(data)>65536:
        raise ValueError('Content pack exceeds 64 KiB.')
    document=json.loads(data,object_pairs_hook=unique_object)
    if (not isinstance(document,dict) or set(document)!={'version',collection}
            or type(document['version']) is not int or document['version']!=1):
        raise ValueError(f'Expected a version 1 pack with a {collection} collection.')
    items=document[collection]
    if not isinstance(items,list) or not 1<=len(items)<=100:
        raise ValueError(f'Pack must contain 1–100 {collection} entries.')
    return source,items
