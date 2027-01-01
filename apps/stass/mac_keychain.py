"""Store the workspace catalog in the current macOS user's Keychain."""
import ctypes as ct
import hashlib
import os


def workspace_catalog(root, data=None):
    security = ct.CDLL('/System/Library/Frameworks/Security.framework/Security')
    core = ct.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    pointer, uint = ct.c_void_p, ct.c_uint32
    security.SecKeychainFindGenericPassword.argtypes = [
        pointer, uint, ct.c_char_p, uint, ct.c_char_p,
        ct.POINTER(uint), ct.POINTER(pointer), ct.POINTER(pointer)]
    security.SecKeychainAddGenericPassword.argtypes = [
        pointer, uint, ct.c_char_p, uint, ct.c_char_p, uint, ct.c_char_p, pointer]
    security.SecKeychainItemModifyAttributesAndData.argtypes = [pointer, pointer, uint, ct.c_char_p]
    security.SecKeychainItemFreeContent.argtypes = [pointer, pointer]
    core.CFRelease.argtypes = [pointer]
    account = hashlib.sha256(os.fsencode(root.resolve())).hexdigest().encode()
    service = b'ai.skillto.studio.workspaces'
    attributes = (None, len(service), service, len(account), account)
    length, password, item = uint(), pointer(), pointer()
    status = security.SecKeychainFindGenericPassword(
        *attributes, ct.byref(length), ct.byref(password), ct.byref(item))
    try:
        if status == -25300:
            if data is None:
                return None
            status = security.SecKeychainAddGenericPassword(*attributes, len(data), data, None)
        elif status == 0:
            if data is None:
                return ct.string_at(password, length.value)
            status = security.SecKeychainItemModifyAttributesAndData(item, None, len(data), data)
        if status != 0:
            raise ValueError(f'无法访问 macOS 钥匙串中的工作台配置 ({status})')
    finally:
        if password:
            security.SecKeychainItemFreeContent(None, password)
        if item:
            core.CFRelease(item)
