"""Run with PYTHONPATH pointing first to the exact patched wheel overlay(s)."""
import argparse
import importlib.metadata as metadata
import pathlib
import sys
import tempfile

def block_connections(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "os.system"}:
        raise RuntimeError("offline verification: " + event)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("overlay", type=pathlib.Path)
    parser.add_argument("--additional-overlay", type=pathlib.Path)
    args = parser.parse_args()
    sys.addaudithook(block_connections)
    import certifi, lxml_html_clean, setuptools
    from opentelemetry import trace
    modules = {"certifi": (certifi, "2026.10.18"), "lxml-html-clean": (lxml_html_clean, "0.4.7"),
               "opentelemetry-api": (trace, "1.45.2"), "setuptools": (setuptools, "84.1.0")}
    def verify(packages, root):
        for name, (mod, version) in packages.items():
            assert metadata.version(name) == version
            assert pathlib.Path(mod.__file__).resolve().is_relative_to(root.resolve()), name
    verify(modules, args.overlay)
    assert len(pathlib.Path(certifi.where()).read_bytes()) > 10000
    assert "amostra" in lxml_html_clean.Cleaner().clean_html("<p>amostra</p>")
    with trace.get_tracer("audit").start_as_current_span("offline"):
        pass
    assert setuptools.find_packages(where=".", include=["core"]) == ["core"]
    print("PASS: four patched-wheel paths, versions and functional checks.")
    if args.additional_overlay:
        import filelock, transformers
        verify({"filelock": (filelock, "4.3.0"), "transformers": (transformers, "5.25.0")}, args.additional_overlay)
        with tempfile.TemporaryDirectory() as tmp:
            lock = filelock.FileLock(str(pathlib.Path(tmp)/"ordinary.lock"))
            with lock:
                assert lock.is_locked
            assert not lock.is_locked
            config = transformers.AutoConfig.for_model("bert", hidden_size=32)
            config.save_pretrained(tmp)
            assert transformers.AutoConfig.from_pretrained(tmp, local_files_only=True).hidden_size == 32
        print("PASS: offline file lock acquire/release and local transformer config round-trip.")

if __name__ == "__main__":
    main()
