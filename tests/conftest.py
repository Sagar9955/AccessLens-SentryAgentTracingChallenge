"""Offline tests must never send events to the live Sentry project."""
import os
os.environ['SENTRY_DSN']=''
