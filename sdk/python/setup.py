from setuptools import Distribution, Extension, find_packages, setup
from wheel.bdist_wheel import bdist_wheel

try:
    import numpy

    include_dirs = [numpy.get_include()]
except ImportError:  # pragma: no cover - the fallback keeps the pure wheel valid
    include_dirs = []


class PlatformDistribution(Distribution):
    def has_ext_modules(self):
        return True


class PlatformWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        self.root_is_pure = False

    def get_tag(self):
        _, _, platform = super().get_tag()
        return "py3", "none", platform


ext_modules = []
if include_dirs:
    ext_modules = [
        Extension(
            "prdu_ntt._fast",
            ["prdu_ntt/_fast.c"],
            include_dirs=include_dirs,
            # A toolchain that cannot build the extension must not break the
            # wheel: the adapter falls back to ctypes when _fast is absent.
            optional=True,
        )
    ]


setup(
    name="prdu-ntt-unified",
    version="0.1.0",
    packages=find_packages(),
    package_data={"prdu_ntt": ["_native/*"]},
    include_package_data=True,
    ext_modules=ext_modules,
    distclass=PlatformDistribution,
    cmdclass={"bdist_wheel": PlatformWheel},
    zip_safe=False,
)
