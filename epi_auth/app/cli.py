"""Cria o primeiro usuário (ou outros) sem expor a senha na linha de comando.

    EPI_JWT_SECRET=... AUTH_DB_PATH=./auth.db python -m app.cli create-user --username ana --name "Ana Lima" --role SUPERVISOR --sectors PIER_BORDO
    python -m app.cli set-scope --username ana --sectors PIER_BORDO,PATIO_CARGA     (usuário já existente)
    ... --username joao --name "João" --role FUNCIONARIO --employee-code FUNC-000002
"""
from __future__ import annotations

import argparse
import getpass
import sys

from app.api.deps import get_service
from app.service import AuthError


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="epi_auth")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("--username", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--role", required=True, choices=["OPERADOR", "SUPERVISOR", "FUNCIONARIO"])
    c.add_argument("--employee-code", default=None, help="só FUNCIONARIO: código do cadastro (ex.: FUNC-000002)")
    c.add_argument("--sectors", default="", help="só SUPERVISOR: setores separados por vírgula (ex.: PIER_BORDO,PATIO_CARGA)")
    sc = sub.add_parser("set-scope", help="muda os setores do supervisor e/ou o código do funcionário de um usuário existente")
    sc.add_argument("--username", required=True)
    sc.add_argument("--employee-code", default=None)
    sc.add_argument("--sectors", default=None, help="setores separados por vírgula; vazio remove todos")
    args = p.parse_args(argv)
    if args.cmd == "set-scope":
        try:
            u = get_service().set_scope(args.username, args.employee_code,
                                        None if args.sectors is None else [x for x in args.sectors.split(",") if x.strip()])
        except (AuthError, Exception) as exc:      # noqa: BLE001 - mensagem clara para quem usa o terminal
            print(f"Erro: {exc.__class__.__name__}: {exc}", file=sys.stderr)
            return 1
        print(f"Atualizado: {u.username} ({u.role}) código={u.employee_code} setores={list(u.sectors)}")
        return 0
    pwd = getpass.getpass("Senha: ")
    if pwd != getpass.getpass("Repita a senha: "):
        print("As senhas não conferem.", file=sys.stderr)
        return 2
    try:
        u = get_service().create_user(args.username, args.name, args.role, pwd, args.employee_code,
                                    [x for x in args.sectors.split(",") if x.strip()])
    except AuthError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    extra = f" código={u.employee_code}" if u.employee_code else (f" setores={list(u.sectors)}" if u.sectors else "")
    print(f"Usuário criado: {u.username} ({u.role}){extra}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
