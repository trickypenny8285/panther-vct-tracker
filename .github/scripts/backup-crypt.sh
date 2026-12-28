#!/usr/bin/env bash
# Encrypt or decrypt a database backup with $DB_BACKUP_PASSPHRASE.
#   backup-crypt.sh encrypt data/tracker.db tracker.db.enc
#   backup-crypt.sh decrypt tracker.db.enc data/tracker.db
# The repo is public, so any signed-in GitHub user can download the encrypted file and guess
# passphrases on their own computer. Two things make that hopeless: a long passphrase, and many
# rounds of key derivation per guess (OpenSSL's default is only 10,000).
# Changing CIPHER makes the backups made before unreadable.
set -euo pipefail
CIPHER=(-aes-256-cbc -pbkdf2 -md sha256 -iter 1000000)
MIN_LENGTH=20

mode=$1 in=$2 out=$3
case "$mode" in
  encrypt)
    if [ "${#DB_BACKUP_PASSPHRASE}" -lt "$MIN_LENGTH" ]; then
      echo "::error::DB_BACKUP_PASSPHRASE is shorter than $MIN_LENGTH characters. No backup was made; use a long random one."
      exit 1
    fi
    openssl enc -e "${CIPHER[@]}" -salt -pass env:DB_BACKUP_PASSPHRASE -in "$in" -out "$out" ;;
  decrypt)
    # Through a second file, so a wrong passphrase never leaves garbage where the database goes.
    trap 'rm -f "$out.part"' EXIT
    openssl enc -d "${CIPHER[@]}" -pass env:DB_BACKUP_PASSPHRASE -in "$in" -out "$out.part"
    mv "$out.part" "$out" ;;
  *) echo "usage: $0 encrypt|decrypt IN OUT" >&2; exit 2 ;;
esac
