#define COBJMACROS
#include <windows.h>
#include <mmdeviceapi.h>
#include <string.h>

static int scenario, owned, enumeration, acquired, allocated;
static IMMDeviceEnumerator fakeEnumerator;
static IMMDevice fakeDevice;
static WCHAR result[513];

static void checkState(int condition) {
    if (!condition) ExitProcess(42);
}

static HRESULT initForTest(void *reserved, unsigned long flags) {
    checkState(reserved == NULL && flags == COINIT_MULTITHREADED);
    checkState(!owned && !enumeration && !acquired && !allocated);
    ++scenario;
    if (scenario == 10) return E_FAIL;
    if (scenario == 2) return RPC_E_CHANGED_MODE;
    owned = 1;
    return scenario == 1 ? S_OK : S_FALSE;
}

static HRESULT createForTest(const CLSID *cls, void *outer, unsigned long context, const IID *iid, void **value) {
    static const unsigned char expectedClass[16] = {0x95, 0x03, 0xde, 0xbc, 0x2f, 0xe5, 0x7c, 0x46, 0x8e, 0x3d, 0xc4, 0x57, 0x92, 0x91, 0x69, 0x2e};
    static const unsigned char expectedInterface[16] = {0xd2, 0x64, 0x56, 0xa9, 0x14, 0x96, 0x35, 0x4f, 0xa7, 0x46, 0xde, 0x8d, 0xb6, 0x36, 0x17, 0xe6};
    checkState(outer == NULL && context == CLSCTX_INPROC_SERVER && value != NULL);
    checkState(cls && sizeof(*cls) == 16 && !memcmp(cls, expectedClass, 16));
    checkState(iid && sizeof(*iid) == 16 && !memcmp(iid, expectedInterface, 16));
    checkState(!enumeration && (owned || scenario == 2));
    if (scenario == 9) return E_FAIL;
    *value = &fakeEnumerator;
    enumeration = 1;
    return S_OK;
}

static HRESULT endpointForTest(IMMDeviceEnumerator *self, EDataFlow flow, ERole role, IMMDevice **device) {
    checkState(self == &fakeEnumerator && enumeration && !acquired && role == eCommunications);
    checkState(flow == (scenario == 2 ? eRender : eCapture));
    if (scenario == 3) return HRESULT_FROM_WIN32(ERROR_NOT_FOUND);
    if (scenario == 4) return E_FAIL;
    acquired = 1;
    *device = &fakeDevice;
    return S_OK;
}

static HRESULT idForTest(IMMDevice *self, LPWSTR *id) {
    checkState(self == &fakeDevice && acquired && !allocated);
    if (scenario == 8) return E_FAIL;
    if (scenario == 11) {
        *id = NULL;
        return S_OK;
    }
    int length = scenario == 5 ? 511 : scenario == 6 ? 512 : scenario == 7 ? 0 : 1;
    for (int i = 0; i < length; ++i) result[i] = scenario == 2 ? L'R' : L'C';
    result[length] = 0;
    *id = result;
    allocated = 1;
    return S_OK;
}

static void freeForTest(void *id) {
    checkState(allocated && id == result);
    allocated = 0;
}

static void releaseDevice(IMMDevice *self) {
    checkState(acquired && self == &fakeDevice && !allocated);
    acquired = 0;
}

static void releaseEnumerator(IMMDeviceEnumerator *self) {
    checkState(enumeration && self == &fakeEnumerator && !acquired);
    enumeration = 0;
}

static void finishForTest(void) {
    checkState(owned && !enumeration && !acquired && !allocated);
    owned = 0;
}

#undef IMMDeviceEnumerator_GetDefaultAudioEndpoint
#undef IMMDevice_GetId
#undef IMMDevice_Release
#undef IMMDeviceEnumerator_Release
#define CoInitializeEx(reserved, flags) initForTest(reserved, flags)
#define CoCreateInstance(cls, outer, context, iid, obj) createForTest(cls, outer, context, iid, obj)
#define IMMDeviceEnumerator_GetDefaultAudioEndpoint endpointForTest
#define IMMDevice_GetId idForTest
#define IMMDevice_Release releaseDevice
#define IMMDeviceEnumerator_Release releaseEnumerator
#define CoTaskMemFree freeForTest
#define CoUninitialize finishForTest
#include "Bridge.inc"
