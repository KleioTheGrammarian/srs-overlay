"""Run them all from the project's folder:  python -m unittest"""
import gc

# A window that a test has finished with must be freed by the main thread, as Tk ends the program otherwise. Python
# frees such leftovers in whichever thread is running when it's time to, so while the tests run it doesn't.
gc.disable()
