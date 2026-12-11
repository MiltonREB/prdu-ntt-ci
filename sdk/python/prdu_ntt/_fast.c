#define PY_SSIZE_T_CLEAN
#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION

#include <Python.h>
#include <numpy/arrayobject.h>
#include <stdint.h>
#include <stddef.h>

typedef int (*prdu_correlate_fn)(void *engine, const uint8_t *bits, size_t length,
                                 uint32_t *output, size_t output_capacity,
                                 size_t *output_length, int mode, int *native_status);

static PyObject *correlate(PyObject *self, PyObject *args) {
    unsigned long long fn_address;
    unsigned long long engine;
    Py_buffer bits;
    int mode;
    if (!PyArg_ParseTuple(args, "KKy*i", &fn_address, &engine, &bits, &mode)) {
        return NULL;
    }
    if (bits.len < 2 || (bits.len & 1)) {
        PyBuffer_Release(&bits);
        PyErr_SetString(PyExc_ValueError,
                        "input length must be even and between 2 and 2^22");
        return NULL;
    }
    npy_intp dims[1];
    dims[0] = (npy_intp)(2 * bits.len - 1);
    PyObject *array = PyArray_SimpleNew(1, dims, NPY_UINT32);
    if (array == NULL) {
        PyBuffer_Release(&bits);
        return NULL;
    }
    size_t output_length = 0;
    int native_status = 0;
    int status = ((prdu_correlate_fn)fn_address)(
        (void *)engine, (const uint8_t *)bits.buf, (size_t)bits.len,
        (uint32_t *)PyArray_DATA((PyArrayObject *)array), (size_t)dims[0],
        &output_length, mode, &native_status);
    PyBuffer_Release(&bits);
    if (status != 0 || output_length != (size_t)dims[0]) {
        Py_DECREF(array);
        if (status == 1) {
            PyErr_SetString(PyExc_ValueError,
                            "input length must be even and between 2 and 2^22");
        } else if (status == 2) {
            PyErr_SetString(PyExc_ValueError,
                            "input may contain only 0 and 1 and must contain equal numbers of them");
        } else {
            PyErr_Format(PyExc_RuntimeError, "native status %d (native %d)",
                         status, native_status);
        }
        return NULL;
    }
    return array;
}

static PyMethodDef methods[] = {
    {"correlate", correlate, METH_VARARGS,
     "Call the loaded engine and return the correlation coefficients."},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT,
    "_fast",
    "Native fast path for the PRDU NTT engine.",
    -1,
    methods,
};

PyMODINIT_FUNC PyInit__fast(void) {
    import_array();
    return PyModule_Create(&module);
}
