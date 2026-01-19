/**
 * DAS MEI Scraper Service
 * 
 * Baseado em: https://github.com/engmsilva/scraping-das-mei
 * Usa Puppeteer + Stealth para evitar detecção de robô
 */

const express = require('express');
const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');
const AdblockerPlugin = require('puppeteer-extra-plugin-adblocker');
const path = require('path');
const fs = require('fs');

// Plugins anti-detecção
puppeteer.use(StealthPlugin());
puppeteer.use(AdblockerPlugin({ blockTrackers: true }));

const app = express();
app.use(express.json());

const PORT = process.env.PORT || 3007;
const DOWNLOAD_PATH = '/tmp/das';

// Garante diretório de download
if (!fs.existsSync(DOWNLOAD_PATH)) {
    fs.mkdirSync(DOWNLOAD_PATH, { recursive: true });
}

// URL do PGMEI (versão básica, só precisa de CNPJ)
const PGMEI_URL = 'https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/Identificacao';

let browser = null;

async function getBrowser() {
    if (!browser || !browser.isConnected()) {
        console.log('🚀 Iniciando navegador com stealth...');
        browser = await puppeteer.launch({
            headless: 'new',
            args: [
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-dev-shm-usage',
                '--disable-accelerated-2d-canvas',
                '--disable-gpu',
                '--window-size=1920,1080'
            ]
        });
    }
    return browser;
}

/**
 * Gera DAS para um CNPJ em um período específico
 */
app.post('/gerar-das', async (req, res) => {
    const { cnpj, ano, mes } = req.body;

    if (!cnpj || cnpj.length !== 14) {
        return res.status(400).json({ error: 'CNPJ inválido (14 dígitos)' });
    }

    const anoAtual = new Date().getFullYear();
    const targetAno = ano || anoAtual;
    const targetMes = mes || new Date().getMonth() + 1;

    console.log(`📄 Gerando DAS: CNPJ=${cnpj} Ano=${targetAno} Mês=${targetMes}`);

    let page = null;

    try {
        const browser = await getBrowser();
        page = await browser.newPage();

        // Configura download
        const client = await page.target().createCDPSession();
        await client.send('Page.setDownloadBehavior', {
            behavior: 'allow',
            downloadPath: DOWNLOAD_PATH
        });

        // Viewport realista
        await page.setViewport({ width: 1920, height: 1080 });

        // Navega para PGMEI
        console.log('📡 Acessando PGMEI...');
        await page.goto(PGMEI_URL, {
            waitUntil: 'networkidle2',
            timeout: 90000  // Aumentado para 90s
        });

        // Screenshot após carregar
        const screenshot1 = await page.screenshot({ encoding: 'base64', fullPage: true });
        console.log('📸 Screenshot 1: Página inicial carregada');

        // Preenche CNPJ
        console.log('📝 Preenchendo CNPJ...');
        await page.waitForSelector('#cnpj', { timeout: 15000 });
        await page.type('#cnpj', cnpj, { delay: 100 });

        // Screenshot após preencher
        const screenshot2 = await page.screenshot({ encoding: 'base64', fullPage: true });
        console.log('📸 Screenshot 2: CNPJ preenchido');

        // Clica em continuar
        console.log('🖱️ Clicando em continuar...');
        await page.click('button[type="submit"], input[type="submit"], .btn-primary');

        // Aguarda carregar menu com timeout maior
        try {
            await page.waitForNavigation({
                waitUntil: 'networkidle2',
                timeout: 90000  // Aumentado para 90s
            });
            console.log('✅ Navegação concluída');
        } catch (navError) {
            // Se falhar, tenta esperar por elementos específicos
            console.log('⚠️ Timeout na navegação, tentando aguardar elementos...');
            await page.waitForTimeout(5000);

            // Screenshot para debug
            const screenshotError = await page.screenshot({ encoding: 'base64', fullPage: true });

            // Verifica se há CAPTCHA ou mensagem de erro
            const pageContent = await page.content();
            if (pageContent.includes('captcha') || pageContent.includes('CAPTCHA')) {
                throw new Error('CAPTCHA detectado - não é possível prosseguir automaticamente');
            }

            // Se não hououtros erros, continua
            console.log('⚠️ Continuando mesmo com timeout...');
        }

        // Clica em "Emitir Guia de Pagamento (DAS)"
        console.log('🖱️ Clicando em Emitir DAS...');

        // Procura link por texto
        const clicked = await page.evaluate(() => {
            const links = Array.from(document.querySelectorAll('a'));
            const dasLink = links.find(a => a.textContent.includes('Emitir Guia de Pagamento'));
            if (dasLink) {
                dasLink.click();
                return true;
            }
            return false;
        });

        if (!clicked) {
            // Tenta clicar por href
            await page.click('a[href*="EmitirDas"], a[href*="emitirdas"], a[href*="PGDASD"]').catch(() => { });
        }

        await page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 30000 });

        // Seleciona ano
        console.log(`📅 Selecionando ano ${targetAno}...`);
        await page.waitForSelector('select#anoCalendario, select[name*="ano"]', { timeout: 10000 });
        await page.select('select#anoCalendario, select[name*="ano"]', String(targetAno));

        // Aguarda carregar meses
        await page.waitForTimeout(1000);

        // Seleciona mês (checkbox ou link)
        console.log(`📅 Selecionando mês ${targetMes}...`);
        const mesSelector = `input[value="${targetMes}"], input[name*="mes"][value="${targetMes}"]`;
        const mesCheckbox = await page.$(mesSelector);

        if (mesCheckbox) {
            await mesCheckbox.click();
        } else {
            // Tenta clicar no link do mês via evaluate
            const mesNomes = ['', 'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
                'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
            await page.evaluate((mesNome) => {
                const cells = Array.from(document.querySelectorAll('td'));
                const cell = cells.find(td => td.textContent.includes(mesNome));
                if (cell) cell.click();
            }, mesNomes[targetMes]);
        }

        // Clica em "Imprimir/Visualizar PDF" ou "Apurar/Gerar DAS"
        console.log('🖨️ Gerando PDF...');
        await page.waitForTimeout(1000);

        // Clica no botão de gerar/imprimir
        const btnClicked = await page.evaluate(() => {
            const inputs = Array.from(document.querySelectorAll('input[type="submit"], input[type="button"], button'));
            const btn = inputs.find(i => i.value?.match(/imprimir|pdf|gerar|apurar/i) || i.textContent?.match(/imprimir|pdf|gerar|apurar/i));
            if (btn) { btn.click(); return true; }
            return false;
        });

        if (!btnClicked) {
            await page.click('input[type="submit"], button[type="submit"]').catch(() => { });
        }

        // Aguarda download ou nova página
        await page.waitForTimeout(5000);

        // Verifica se há PDF disponível
        const files = fs.readdirSync(DOWNLOAD_PATH).filter(f => f.endsWith('.pdf'));
        const latestFile = files.sort().pop();

        if (latestFile) {
            const pdfPath = path.join(DOWNLOAD_PATH, latestFile);
            const pdfBuffer = fs.readFileSync(pdfPath);
            const pdfBase64 = pdfBuffer.toString('base64');

            console.log(`✅ DAS gerado: ${latestFile}`);

            // Limpa arquivo após enviar
            fs.unlinkSync(pdfPath);

            return res.json({
                success: true,
                cnpj,
                ano: targetAno,
                mes: targetMes,
                pdf_base64: pdfBase64,
                filename: `DAS_${cnpj}_${targetAno}_${targetMes}.pdf`
            });
        }

        // Se não baixou, tenta screenshot como fallback
        const screenshot = await page.screenshot({ encoding: 'base64', fullPage: true });

        return res.json({
            success: false,
            error: 'PDF não foi baixado',
            screenshot_base64: screenshot,
            message: 'Verifique o screenshot para diagnóstico'
        });

    } catch (error) {
        console.error('❌ Erro:', error.message);

        // Screenshot para debug
        let screenshot = null;
        if (page) {
            try {
                screenshot = await page.screenshot({ encoding: 'base64', fullPage: true });
            } catch (e) { }
        }

        return res.status(500).json({
            error: 'SCRAPING_FAILED',
            message: error.message,
            screenshot_base64: screenshot
        });
    } finally {
        if (page) await page.close();
    }
});

/**
 * Lista períodos disponíveis para um CNPJ
 */
app.post('/listar-periodos', async (req, res) => {
    const { cnpj } = req.body;

    if (!cnpj || cnpj.length !== 14) {
        return res.status(400).json({ error: 'CNPJ inválido' });
    }

    // TODO: Implementar listagem de períodos em aberto
    // Por enquanto retorna ano atual
    const anoAtual = new Date().getFullYear();
    const mesAtual = new Date().getMonth() + 1;

    return res.json({
        cnpj,
        periodos: [
            { ano: anoAtual, mes: mesAtual, descricao: `${mesAtual}/${anoAtual}` }
        ]
    });
});

/**
 * Debug endpoint - Captura screenshot da página PGMEI
 */
app.post('/debug', async (req, res) => {
    const { cnpj } = req.body;
    let page = null;

    try {
        const browser = await getBrowser();
        page = await browser.newPage();
        await page.setViewport({ width: 1920, height: 1080 });

        // Navega e tira screenshot
        console.log('📡 Navegando para PGMEI (debug)...');
        await page.goto(PGMEI_URL, {
            waitUntil: 'networkidle2',
            timeout: 90000
        });

        if (cnpj) {
            await page.waitForSelector('#cnpj', { timeout: 15000 });
            await page.type('#cnpj', cnpj, { delay: 100 });
        }

        const screenshot = await page.screenshot({ encoding: 'base64', fullPage: true });
        const html = await page.content();

        return res.json({
            success: true,
            screenshot_base64: screenshot,
            has_captcha: html.includes('captcha') || html.includes('CAPTCHA'),
            page_title: await page.title(),
            url: page.url()
        });
    } catch (error) {
        return res.status(500).json({
            error: error.message,
            screenshot_base64: page ? await page.screenshot({ encoding: 'base64' }).catch(() => null) : null
        });
    } finally {
        if (page) await page.close();
    }
});

/**
 * Health check
 */
app.get('/health', (req, res) => {
    res.json({ status: 'ok', service: 'das-scraper', mode: 'puppeteer-stealth' });
});

// Graceful shutdown
process.on('SIGTERM', async () => {
    console.log('👋 Encerrando...');
    if (browser) await browser.close();
    process.exit(0);
});

app.listen(PORT, () => {
    console.log(`🎭 DAS Scraper Service rodando na porta ${PORT}`);
    console.log(`   Usando Puppeteer + Stealth (anti-detecção)`);
});
