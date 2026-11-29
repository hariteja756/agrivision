"""A tiny stand-in for the `streamlit` module so page code can be exercised without a browser.

Widgets return their default (or a value preset in `inputs`, keyed by widget key or label);
buttons return True once if their label contains a string in `presses`.
"""
from __future__ import annotations

import datetime
import types


class Rerun(BaseException):
    pass


class Stop(BaseException):
    pass


class SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __setattr__(self, name, value):
        self[name] = value


class Ctx:
    def __init__(self, st):
        self._st = st

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):
        return getattr(self._st, name)


class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.session_state = SessionState()
        self.inputs: dict = {}
        self.presses: list[str] = []
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.successes: list[str] = []
        self.exceptions: list[BaseException] = []
        self.images: list = []
        self.secrets: dict = {}
        self.sidebar = Ctx(self)

    # --- plain output -------------------------------------------------------
    def error(self, msg="", *a, **k): self.errors.append(str(msg))
    def warning(self, msg="", *a, **k): self.warnings.append(str(msg))
    def success(self, msg="", *a, **k): self.successes.append(str(msg))
    def exception(self, exc, *a, **k): self.exceptions.append(exc)
    def image(self, data, *a, **k): self.images.append(data)
    def rerun(self): raise Rerun()
    def stop(self): raise Stop()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None  # markdown, caption, title, metric, progress, divider...

    # --- containers ---------------------------------------------------------
    def container(self, *a, **k): return Ctx(self)
    def expander(self, *a, **k): return Ctx(self)
    def form(self, *a, **k): return Ctx(self)
    def spinner(self, *a, **k): return Ctx(self)
    def chat_message(self, *a, **k): return Ctx(self)
    def columns(self, spec, **k): return [Ctx(self) for _ in range(spec if isinstance(spec, int) else len(spec))]
    def tabs(self, labels): return [Ctx(self) for _ in labels]

    def cache_resource(self, func=None, **kwargs):
        return func if callable(func) else (lambda f: f)

    # --- inputs -------------------------------------------------------------
    def _value(self, key, label, default):
        return self.inputs.get(key if key in self.inputs else label, default)

    def _pressed(self, label):
        for text in list(self.presses):
            if text in str(label):
                self.presses.remove(text)
                return True
        return False

    def button(self, label, key=None, on_click=None, args=(), **k):
        if self._pressed(label):
            if on_click:
                on_click(*args)
            return True
        return False

    form_submit_button = button
    def download_button(self, *a, **k): return False

    def text_input(self, label, value="", key=None, **k): return self._value(key, label, value)
    def text_area(self, label, value="", key=None, **k): return self._value(key, label, value)
    def checkbox(self, label, value=False, key=None, **k): return self._value(key, label, value)
    def chat_input(self, placeholder="", key=None, **k): return self._value(key, placeholder, None)

    def selectbox(self, label, options, index=0, key=None, format_func=None, **k):
        options = list(options)
        return self._value(key, label, options[index] if options else None)

    def radio(self, label, options, index=0, key=None, **k):
        options = list(options)
        return self._value(key, label, options[index])

    def slider(self, label, min_value=0, max_value=100, value=None, step=None, key=None, **k):
        return self._value(key, label, min_value if value is None else value)

    def number_input(self, label, min_value=None, max_value=None, value=None, key=None, **k):
        return self._value(key, label, value if value is not None else (min_value or 0))

    def date_input(self, label, value=None, key=None, **k):
        return self._value(key, label, value or datetime.date.today())

    def file_uploader(self, label, key=None, accept_multiple_files=False, **k):
        return self._value(key, label, [] if accept_multiple_files else None)
