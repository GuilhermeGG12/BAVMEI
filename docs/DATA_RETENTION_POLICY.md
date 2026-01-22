# Política de Retenção de Dados - Balcão Virtual MEI

> **Data de vigência**: Janeiro 2026  
> **Base Legal**: Lei nº 13.709/2018 (LGPD)  
> **Responsável**: Administrador do Sistema

---

## 1. Objetivo

Esta política estabelece os procedimentos para coleta, armazenamento, tratamento e exclusão de dados pessoais dos titulares que utilizam o serviço Balcão Virtual MEI.

---

## 2. Dados Coletados

### 2.1 Dados de Identificação

| Dado | Finalidade | Base Legal |
|------|------------|------------|
| Telefone (WhatsApp) | Comunicação | Execução de contrato |
| CNPJ | Identificação do MEI | Execução de contrato |
| Razão Social | Identificação | Execução de contrato |

### 2.2 Dados de Interação

| Dado | Finalidade | Base Legal |
|------|------------|------------|
| Mensagens | Prestação de serviço | Execução de contrato |
| Arquivos enviados | Prestação de serviço | Execução de contrato |
| Timestamps | Auditoria e qualidade | Legítimo interesse |

---

## 3. Período de Retenção

| Tipo de Dado | Período | Justificativa |
|--------------|---------|---------------|
| Atendimentos ativos | Indefinido | Necessário para prestação do serviço |
| Atendimentos resolvidos | 5 anos | Obrigação legal (Art. 206, §3º, V do CC) |
| Mensagens | 5 anos | Prova de prestação de serviço |
| Pagamentos | 5 anos | Obrigação fiscal (CTN Art. 173) |
| Solicitações LGPD | Permanente | Prova de conformidade legal |

---

## 4. Direitos do Titular (LGPD Art. 18)

O titular dos dados pode, a qualquer momento, exercer os seguintes direitos:

### 4.1 Direito de Acesso (Art. 18, II)
O titular pode solicitar acesso aos seus dados pessoais tratados pelo sistema.

### 4.2 Direito de Correção (Art. 18, III)
O titular pode solicitar a correção de dados incompletos, inexatos ou desatualizados.

### 4.3 Direito de Eliminação (Art. 18, VI)
O titular pode solicitar a exclusão de seus dados pessoais, observadas as retenções legais.

**Procedimento de Exclusão:**
1. Cliente solicita via WhatsApp (palavras-chave: "excluir dados", "lgpd", etc.)
2. Bot pede confirmação digitando "CONFIRMAR"
3. Solicitação registrada no sistema
4. Administrador analisa e aprova/rejeita em até 15 dias
5. Se aprovado: dados anonimizados, mensagens deletadas
6. Cliente recebe confirmação via WhatsApp

### 4.4 Dados que NÃO podem ser excluídos
- Registros de pagamentos (obrigação fiscal)
- Logs de solicitações LGPD (prova de conformidade)
- Dados necessários para defesa em processos judiciais

---

## 5. Processo de Anonimização

Quando aprovada a exclusão:

```
ANTES:
  phone: 5511999887766
  cnpj: 12345678000199
  razao_social: EMPRESA EXEMPLO LTDA
  
DEPOIS:
  phone: ANONYMOUS
  cnpj: NULL
  razao_social: DADO EXCLUÍDO (LGPD)
```

- Mensagens: DELETADAS permanentemente
- Atendimento: ANONIMIZADO (mantém estatísticas)
- Pagamentos: MANTIDOS (obrigação fiscal)

---

## 6. Registro de Solicitações LGPD

Todas as solicitações são registradas na tabela `lgpd_requests`:

| Campo | Descrição |
|-------|-----------|
| phone | Telefone do solicitante |
| request_type | Tipo (exclusion, export) |
| status | pending, approved, rejected |
| requested_at | Data/hora da solicitação |
| processed_at | Data/hora do processamento |
| processed_by | Admin que processou |
| rejection_reason | Motivo (se rejeitado) |

---

## 7. Prazo de Atendimento

Conforme LGPD Art. 18, §3º:
- **Prazo simplificado**: Imediato ou 15 dias
- **Prazo declaração completa**: 15 dias, prorrogáveis por mais 15

O sistema está configurado para:
- Registrar solicitação: Imediato
- Processar exclusão: Até 15 dias úteis
- Notificar titular: Imediato após processamento

---

## 8. Contato

Para exercício de direitos ou dúvidas sobre tratamento de dados:
- **WhatsApp**: [Número do serviço]
- **Email**: [email de contato - a definir]

---

## 9. Revisões

| Versão | Data | Alteração |
|--------|------|-----------|
| 1.0 | Jan/2026 | Versão inicial |
