#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LinPrint – Druckdienst für Zebra-Etikettendrucker und CUPS unter Linux
(entwickelt für den 24/7-Betrieb auf dem Raspberry Pi)

  * HTTP/HTTPS-API zum Drucken von PDF, SVG und ZPL
  * Weboberfläche mit Login, Druckersuche und Zebra-Verwaltung
  * Zebra direkt über Netzwerk (TCP 9100) oder USB (/dev/usb/lp*),
    PDF/SVG werden automatisch in ZPL umgewandelt
  * CUPS für Dokument-/Büro-Drucker
  * systemd-Dienst mit Autostart und Watchdog

Nur Python-Standardbibliothek.  Hilfe:  linprint --help

Credits: Adrian Meier
"""

import argparse
import base64
import binascii
import codecs
import collections
import concurrent.futures
import configparser
import csv
import datetime
import errno
import getpass
import glob
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import logging
import logging.handlers
import os
import platform
import random
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import sqlite3
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import threading
import time
import urllib.request
import uuid
import zlib
from email.parser import BytesParser
from email.policy import HTTP as HTTP_POLICY
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

VERSION = "2.0.11"
APP = "linprint"
NAME = "LinPrint"
AUTHOR = "Adrian Meier"
SCRIPT_PATH = os.path.abspath(__file__)
DEFAULT_ROOT = "/opt/linprint"
SERVICE_USER = "linprint"
RAM_LOG_DIR = "/run/linprint"
JOURNALD_DROPIN = "/etc/systemd/journald.conf.d/linprint-sd.conf"
UNIT_PATH = "/etc/systemd/system/linprint.service"
WRAPPER_PATH = "/usr/local/bin/linprint"
DPKG_LIST = "/var/lib/dpkg/info/linprint.list"   # vorhanden = als .deb-Paket installiert
ACCESS_FILE = "/root/linprint-zugang.txt"        # Zugangsdaten nach der Paket-Installation

log = logging.getLogger(APP)

BANNER = r"""
 _    _      ___     _     _
| |  (_)_ _ | _ \_ _(_)_ _| |_
| |__| | ' \|  _/ '_| | ' \  _|
|____|_|_||_|_| |_| |_|_||_\__|
"""


def color(code, text):
    return f"\033[{code}m{text}\033[0m" if (sys.stdout.isatty() or os.environ.get("LINPRINT_COLOR") == "1") else text


def print_banner(subtitle=""):
    print(color("38;5;36", BANNER.rstrip("\n")))
    print(color("2", f"Zebra- & CUPS-Druckdienst · v{VERSION} · by {AUTHOR}"))
    if subtitle:
        print(color("1", f"\n  {subtitle}"))
    print()


def ok(msg):
    print(f"  {color('32', '✓')} {msg}")


def warn(msg):
    print(f"  {color('33', '!')} {msg}")


def fail(msg):
    print(f"  {color('31', '✗')} {msg}")


