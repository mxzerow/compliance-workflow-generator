import * as cheerio from 'cheerio';
import { assertPublicUrl } from './ssrfCheck.js';

export interface ScrapedContent {
  text: string;
  contentType: 'pdf' | 'text';
  buffer?: Buffer;
}

export async function scrapeUrl(url: string, maxScrapeChars: number): Promise<ScrapedContent> {
  await assertPublicUrl(url);

  const response = await fetch(url, {
    headers: { 'User-Agent': 'ComplianceWorkflowGenerator/1.0' },
    signal: AbortSignal.timeout(30_000),
  });

  if (!response.ok) {
    throw new Error(`HTTP ${response.status} fetching ${url}`);
  }

  const contentType = response.headers.get('content-type') ?? '';
  const isPdf =
    contentType.includes('application/pdf') || url.toLowerCase().endsWith('.pdf');

  if (isPdf) {
    const arrayBuffer = await response.arrayBuffer();
    return { text: '', contentType: 'pdf', buffer: Buffer.from(arrayBuffer) };
  }

  const html = await response.text();
  const $ = cheerio.load(html);

  $('script, style, nav, footer, header, noscript').remove();

  let text = $('body').text();
  text = text.replace(/[ \t]{2,}/g, ' ').replace(/\n{3,}/g, '\n\n').trim();

  if (text.length > maxScrapeChars) {
    text = text.slice(0, maxScrapeChars);
  }

  return { text, contentType: 'text' };
}
