"""Pytest конфигурация."""
import os
import sys

# Добавляем корень проекта в sys.path для всех тестов
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
