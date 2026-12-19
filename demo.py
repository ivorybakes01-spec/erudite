"""Run the scripted Eru capability demonstration."""

from runpy import run_module


if __name__ == "__main__":
    run_module("eru.tools.demo", run_name="__main__")
