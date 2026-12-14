"""
Playwright UI test for /inscricao-realizada mobile overflow bug fix.
Validates:
  - No horizontal scroll/overflow at mobile viewports (390x844, 412x915)
  - Result card uses available width without excessive side margins
  - All fields (inscricao, status, nome, cpf, vaga) render from sessionStorage
  - Status badge 'PENDENTE DE PAGAMENTO' does not overflow the card
  - 'Pagar Inscricao' button visible and navigates to /pagamento-pix
  - Desktop (1920x800) 2-column grid regression check

Run with: python -m pytest tests/test_inscricao_realizada_mobile.py  (requires playwright async setup)
This file is primarily a reference of the browser_automation script used by the testing agent.
"""
# NOTE: Executed via browser_automation tool. Kept as documentation/reference.
SESSION_DADOS = {
    "NOME": "XANANA",
    "CPF": "056.691.690-85",
    "__vaga_label": "Cargo 3: Escrivão de Polícia",
    "__protocolo": "2026169085",
}
