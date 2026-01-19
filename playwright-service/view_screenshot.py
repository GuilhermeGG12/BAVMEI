#!/usr/bin/env python3
"""
Script para visualizar screenshots retornados pela API do playwright-service
Funciona em ambientes headless gerando um HTML que pode ser aberto no navegador
"""
import sys
import json
import base64
from pathlib import Path
from datetime import datetime

def save_screenshot_html(json_response, output_html='screenshot.html'):
    """Extrai screenshot e gera HTML para visualização"""
    try:
        data = json.loads(json_response)
        
        # Tenta diferentes campos possíveis
        screenshot_b64 = (
            data.get('screenshot_base64') or 
            data.get('pdf_base64')
        )
        
        if not screenshot_b64:
            print("❌ Nenhum screenshot encontrado no JSON")
            print(f"Campos disponíveis: {list(data.keys())}")
            return False
        
        # Determina o tipo de conteúdo
        is_pdf = 'pdf' in str(data.get('filename', '')).lower()
        mime_type = 'application/pdf' if is_pdf else 'image/png'
        
        # Gera HTML
        html_content = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Screenshot - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</title>
    <style>
        body {{
            margin: 0;
            padding: 20px;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: #2c3e50;
            color: white;
            padding: 20px;
        }}
        .header h1 {{
            margin: 0 0 10px 0;
            font-size: 24px;
        }}
        .info {{
            background: #34495e;
            padding: 15px 20px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
        }}
        .info-item {{
            display: flex;
            flex-direction: column;
        }}
        .info-label {{
            font-size: 12px;
            opacity: 0.8;
            margin-bottom: 4px;
        }}
        .info-value {{
            font-size: 14px;
            font-weight: 500;
        }}
        .content {{
            padding: 20px;
        }}
        img {{
            max-width: 100%;
            height: auto;
            border: 1px solid #ddd;
            border-radius: 4px;
        }}
        .alert {{
            padding: 12px 16px;
            margin-bottom: 20px;
            border-radius: 4px;
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .alert-error {{
            background: #fee;
            border-left: 4px solid #e74c3c;
            color: #c0392b;
        }}
        .alert-warning {{
            background: #fef8e7;
            border-left: 4px solid #f39c12;
            color: #d68910;
        }}
        .alert-success {{
            background: #eafaf1;
            border-left: 4px solid #27ae60;
            color: #229954;
        }}
        .download-btn {{
            display: inline-block;
            padding: 10px 20px;
            background: #3498db;
            color: white;
            text-decoration: none;
            border-radius: 4px;
            margin-top: 10px;
        }}
        .download-btn:hover {{
            background: #2980b9;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📸 Screenshot do Playwright Service</h1>
            <small>{datetime.now().strftime('%d/%m/%Y às %H:%M:%S')}</small>
        </div>
        
        <div class="info">
"""
        
        # Adiciona informações do response
        if data.get('cnpj'):
            html_content += f"""
            <div class="info-item">
                <div class="info-label">CNPJ</div>
                <div class="info-value">{data['cnpj']}</div>
            </div>
"""
        
        if data.get('ano') and data.get('mes'):
            html_content += f"""
            <div class="info-item">
                <div class="info-label">Período</div>
                <div class="info-value">{data['mes']:02d}/{data['ano']}</div>
            </div>
"""
        
        if data.get('page_title'):
            html_content += f"""
            <div class="info-item">
                <div class="info-label">Título da Página</div>
                <div class="info-value">{data['page_title']}</div>
            </div>
"""
        
        if data.get('url'):
            html_content += f"""
            <div class="info-item">
                <div class="info-label">URL</div>
                <div class="info-value" style="font-size: 12px; word-break: break-all;">{data['url']}</div>
            </div>
"""
        
        html_content += """
        </div>
        
        <div class="content">
"""
        
        # Adiciona alertas se houver
        if data.get('error'):
            html_content += f"""
            <div class="alert alert-error">
                <strong>❌ Erro:</strong> {data['error']}
            </div>
"""
        
        if data.get('has_captcha'):
            html_content += """
            <div class="alert alert-warning">
                <strong>⚠️ CAPTCHA Detectado!</strong> O portal está mostrando um desafio CAPTCHA.
            </div>
"""
        
        if data.get('success'):
            html_content += """
            <div class="alert alert-success">
                <strong>✅ Sucesso!</strong> Operação concluída com êxito.
            </div>
"""
        
        # Adiciona a imagem ou PDF
        if is_pdf:
            html_content += f"""
            <embed src="data:{mime_type};base64,{screenshot_b64}" 
                   width="100%" height="800px" type="{mime_type}">
            <br>
            <a href="data:{mime_type};base64,{screenshot_b64}" 
               download="{data.get('filename', 'documento.pdf')}" 
               class="download-btn">
                📥 Baixar PDF
            </a>
"""
        else:
            html_content += f"""
            <img src="data:{mime_type};base64,{screenshot_b64}" alt="Screenshot">
"""
        
        html_content += """
        </div>
    </div>
</body>
</html>
"""
        
        # Salva HTML
        output_path = Path(output_html)
        output_path.write_text(html_content)
        
        abs_path = output_path.absolute()
        print(f"✅ HTML gerado em: {abs_path}")
        print(f"\n🌐 Abra no navegador:")
        print(f"   file://{abs_path}")
        print(f"\nOu copie e cole este caminho no navegador:")
        print(f"   {abs_path}")
        
        # Mostra informações adicionais
        if data.get('has_captcha'):
            print(f"\n🔍 CAPTCHA detectado: {data['has_captcha']}")
        if data.get('error'):
            print(f"⚠️ Erro: {data['error']}")
        
        return True
        
    except json.JSONDecodeError as e:
        print(f"❌ Erro ao decodificar JSON: {e}")
        return False
    except Exception as e:
        print(f"❌ Erro: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Uso:")
        print("  # Ler de arquivo:")
        print("  python view_screenshot.py response.json [output.html]")
        print()
        print("  # Ler de stdin:")
        print("  curl -X POST http://localhost:3007/debug \\")
        print("    -H 'Content-Type: application/json' \\")
        print("    -d '{\"cnpj\": \"22469918000117\"}' | python view_screenshot.py -")
        print()
        print("  # Salvar com nome personalizado:")
        print("  curl ... | python view_screenshot.py - debug_resultado.html")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else 'screenshot.html'
    
    # Lê JSON do arquivo ou stdin
    if input_file == '-':
        json_data = sys.stdin.read()
    else:
        json_data = Path(input_file).read_text()
    
    # Gera HTML
    save_screenshot_html(json_data, output_file)
