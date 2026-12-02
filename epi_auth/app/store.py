"""Cadastro de usuários (memória ou SQLite). Só guarda o hash da senha."""
from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from typing import Optional

ROLES = ("OPERADOR", "SUPERVISOR", "FUNCIONARIO")


@dataclass
class User:
    username: str
    name: str
    role: str
    password_hash: str
    active: bool = True
    employee_code: Optional[str] = None            # só FUNCIONARIO: o código do cadastro (ex.: FUNC-000002)
    sectors: tuple = ()                            # só SUPERVISOR: setores pelos quais responde

    def public(self) -> dict:
        return {"username": self.username, "name": self.name, "role": self.role, "active": self.active,
                "employee_code": self.employee_code, "sectors": list(self.sectors)}


class UserStore:
    def __init__(self, path: str = "") -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, name TEXT NOT NULL, "
                         "role TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)")
        # bancos criados antes do controle de acesso por setor/funcionário: acrescenta as colunas novas
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(users)").fetchall()}
        if "employee_code" not in cols:
            self._db.execute("ALTER TABLE users ADD COLUMN employee_code TEXT")
        if "sectors" not in cols:
            self._db.execute("ALTER TABLE users ADD COLUMN sectors TEXT NOT NULL DEFAULT ''")
        self._db.commit()

    @staticmethod
    def _row(r) -> User:
        return User(username=r[0], name=r[1], role=r[2], password_hash=r[3], active=bool(r[4]),
                    employee_code=r[5] or None, sectors=tuple(x for x in (r[6] or "").split(",") if x))

    def get(self, username: str) -> Optional[User]:
        with self._lock:
            r = self._db.execute("SELECT username,name,role,password_hash,active,employee_code,sectors FROM users WHERE username=?", (username,)).fetchone()
        return self._row(r) if r else None

    def list(self) -> list[User]:
        with self._lock:
            rows = self._db.execute("SELECT username,name,role,password_hash,active,employee_code,sectors FROM users ORDER BY username").fetchall()
        return [self._row(r) for r in rows]

    def add(self, u: User) -> bool:
        with self._lock:
            try:
                self._db.execute("INSERT INTO users (username,name,role,password_hash,active,employee_code,sectors) VALUES (?,?,?,?,?,?,?)",
                                 (u.username, u.name, u.role, u.password_hash, int(u.active), u.employee_code, ",".join(u.sectors)))
                self._db.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def update(self, u: User) -> None:
        with self._lock:
            self._db.execute("UPDATE users SET name=?, role=?, password_hash=?, active=?, employee_code=?, sectors=? WHERE username=?",
                             (u.name, u.role, u.password_hash, int(u.active), u.employee_code, ",".join(u.sectors), u.username))
            self._db.commit()

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
