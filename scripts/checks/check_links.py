#!/usr/bin/env python3
"""
Sprawdza linki względne w plikach Markdown.
Linki prowadzą do istniejących plików, aniż błędów (plik/katalog nie istnieje).

Używa tylko bibliotek standardowych: os, sys, re, pathlib
"""

import os
import sys
import re
from pathlib import Path


def find_relative_links(filepath, content):
    """
    Wyszukuje linki względne w tekście Markdown.
    Format: [tekst](ścieżka) lub [tekst](ścieżka#kotwica)
    Pomija linki ze schematem (https://, mailto:) i same kotwice #...
    
    Zwraca listę tuple (raw_link, text, error_msg)
    """
    links = []
    
    # Regex do łapania nawiasów z potencjalnymi linkami
    pattern = r'\[([^\]]+)\]\(([^)]+)\)'
    
    for match in re.finditer(pattern, content):
        text = match.group(1)
        full_path_with_anchors = match.group(2).strip()
        
        # Separacja ścieżki od kotwicy (np. plik.md#sekcja)
        anchor_match = re.match(r'^(.+?)#(.+)$', full_path_with_anchors, re.MULTILINE)
        if anchor_match:
            link_path = anchor_match.group(1).strip()
            anchor = match.group(2)
        else:
            link_path = full_path_with_anchors.strip()
            anchor = None
        
        # Sprawdzenie czy nie jest linkiem ze schematem
        if re.match(r'(https?|ftp|mailto):', link_path, re.IGNORECASE):
            continue
        
        # Jeśli ma kotwicę, sprawdź czy ta sekcja istnieje w tym pliku
        if anchor:
            # Sprawdź czy kotwica wskazuje na istniejącą sekcję w tym pliku
            with open(filepath, encoding='utf-8') as f:
                file_content = f.read()
            
            anchors_in_file = [h for h in re.finditer(r'^#{1,6}\s+(.+)$', file_content, re.MULTILINE)]
            anchor_text = anchor.lstrip('#').strip()
            anchor_found = False
            for an_match in anchors_in_file:
                if an_match.group(1).lower() == anchor_text.lower():
                    anchor_found = True
                    break
            
            if not anchor_found:
                # Zapisz kotwicę razem z linkiem do komunikatu błędu
                links.append((match.group(0), text, f"{link_path}#{anchor} (kotwica {anchor} nie znaleziona w {filepath})"))
        else:
            # Link do pliku/katalogu - sprawdź czy istnieje
            rel_filepath = Path(filepath).resolve() / link_path
            
            if not rel_filepath.exists():
                links.append((match.group(0), text, f"{link_path} (plik {link_path} nie istnieje)" + 
                                                           (f" w {filepath}" if filepath != str(rel_filepath) else "")))
    
    return links


def check_markdown_file(filepath):
    """
    Sprawdza czy plik Markdown istnieje.
    
    Zwraca bool: True jeśli istnieje, False jeśli nie
    """
    return Path(filepath).exists()


def check_markdown_directory(base_dir):
    """
    Recurensie sprawdza wszystkie pliki Markdown w podanym katalogu.
    
    Zwraca listę błędów (z tuple (plik.md: link -> msg))
    """
    errors = []
    base_dir_resolved = Path(base_dir).resolve()
    
    for root, dirs, files in os.walk(base_dir):
        # Skrypt ignoruje folder .git, __pycache__, node_modules
        dirs[:] = [d for d in dirs if d not in {'.git', '__pycache__', 'node_modules'}]
        
        for filename in files:
            if not (filename.endswith('.md')):
                continue
            
            file_path = Path(root) / filename
            rel_path_to_file = str(file_path.relative_to(base_dir_resolved))
            
            try:
                with open(file_path, encoding='utf-8') as f:
                    content = f.read()
                
                links = find_relative_links(str(file_path), content)
                
                for raw_link, text, error_msg in links:
                    rel_filepath = Path(file_path).parent / str(Path(link_path := error_msg.split(' (')[0].split('#')[0]))
                    
                    if not check_markdown_file(rel_filepath):
                        errors.append(f"{rel_path_to_file}: {raw_link} ({text}) -> {error_msg}")
                        
            except (IOError, OSError) as e:
                print(f"Otwieranie pliku {file_path}: {e}", file=sys.stderr)
    
    return errors


def main():
    # Domyslny katalog dla sprawdzenia
    # Można podać jako argument lub użyć pliku README w rootie repozytorium
    
    if len(sys.argv) > 1:
        base_dir = Path(sys.argv[1]).resolve()
    else:
        # Użyj pliku README w rootie repozytorium
        readme_paths = [p for p in ['README.md', 'docs/README.md'] if (Path(p).exists())]
        if readme_paths:
            base_dir = Path(readme_paths[0]).resolve().parent
        else:
            base_dir = Path.cwd()
    
    errors = check_markdown_directory(base_dir)
    
    # Wypisz błędy po polsku w stylu check_ip_map.py
    if errors:
        print("BŁĘDNE LINKI:")
        for error in sorted(errors):
            print(f"  - {error}")
        sys.exit(1)
    else:
        print("Wszystkie linki są poprawne.")
        sys.exit(0)


if __name__ == "__main__":
    main()
