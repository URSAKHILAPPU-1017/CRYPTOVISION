from datetime import datetime, timezone
import io
import json

from sqlalchemy.orm import Session

from app.models import Portfolio, ReportRecord, User
from app.services.portfolio_service import build_portfolio_summary
from app.services.risk_service import compute_portfolio_risk


def generate_portfolio_pdf_report(portfolio: Portfolio, user: User, db: Session) -> tuple[bytes, ReportRecord]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    summary = build_portfolio_summary(portfolio, user, db, target_currency=user.currency)
    risk = compute_portfolio_risk(portfolio, user, db, window_days=90)
    now = datetime.now(timezone.utc)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, title=f'Crypto Vision Report - {portfolio.name}')
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph('CRYPTO VISION — Portfolio Intelligence Report', styles['Title']))
    story.append(Paragraph(f'Portfolio: {portfolio.name} | Owner: @{user.username} | Generated: {now.strftime("%Y-%m-%d %H:%M UTC")}', styles['Normal']))
    story.append(Paragraph(f'Currency: {summary["currency"]} | Market Source: {summary["market_source"]} ({summary["market_status"]})', styles['Normal']))
    story.append(Spacer(1, 14))

    story.append(Paragraph('1. Portfolio Summary', styles['Heading2']))
    summary_rows = [
        ['Metric', 'Value'],
        ['Total Value', f"{summary['total_value']:,.2f} {summary['currency']}"],
        ['Invested Capital (FIFO)', f"{summary['invested']:,.2f} {summary['currency']}"],
        ['Unrealized P&L', f"{summary['unrealized_pnl']:,.2f} {summary['currency']} ({summary['unrealized_pnl_pct']:+.2f}%)"],
        ['Realized P&L', f"{summary['realized_pnl']:,.2f} {summary['currency']}"],
        ['Composite Risk Score', f"{risk.get('risk_score', 0)}/100 ({risk.get('risk_label', 'N/A')})"],
    ]
    t1 = Table(summary_rows, colWidths=[210, 290])
    t1.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#151B2A')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#293247')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(t1)
    story.append(Spacer(1, 14))

    story.append(Paragraph('2. Asset Allocation (FIFO Cost Basis)', styles['Heading2']))
    if summary['holdings']:
        h_rows = [['Asset', 'Quantity', 'Price', 'Value', 'Allocation', 'Unrealized P&L']]
        for h in summary['holdings']:
            h_rows.append([
                f"{h['symbol']} ({h['name']})",
                f"{h['quantity']:.6f}",
                f"{h['current_price']:,.2f}" if h['current_price'] is not None else 'N/A',
                f"{h['market_value']:,.2f}" if h['market_value'] is not None else 'N/A',
                f"{h['allocation_pct']:.1f}%",
                f"{h['unrealized_pnl']:,.2f}" if h['unrealized_pnl'] is not None else 'N/A',
            ])
        t2 = Table(h_rows, colWidths=[115, 75, 75, 80, 65, 90])
        t2.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1B2335')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#293247')),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(t2)
    else:
        story.append(Paragraph('No active holdings recorded in this portfolio.', styles['Normal']))

    story.append(Spacer(1, 14))
    metrics = risk.get('metrics')
    if metrics:
        story.append(Paragraph('3. Risk Metrics (Trailing 90D)', styles['Heading2']))
        r_rows = [
            ['Annualized Volatility', f"{metrics.get('annualized_volatility_pct')}%"],
            ['Sharpe Ratio', f"{metrics.get('sharpe_ratio')}"],
            ['Sortino Ratio', f"{metrics.get('sortino_ratio')}"],
            ['Maximum Drawdown', f"{metrics.get('max_drawdown_pct')}%"],
            ['Daily VaR (95%)', f"{metrics.get('var_95_daily_pct')}%"],
            ['Daily CVaR (95%)', f"{metrics.get('cvar_95_daily_pct')}%"],
            ['Beta vs BTC', f"{metrics.get('beta_vs_btc')}"],
        ]
        t3 = Table(r_rows, colWidths=[210, 290])
        t3.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#293247')), ('PADDING', (0, 0), (-1, -1), 5)]))
        story.append(t3)

    story.append(Spacer(1, 16))
    story.append(Paragraph('Disclaimer: Crypto Vision reports reflect user-recorded FIFO transactions and provider market prices at generation time. Historical metrics and risk estimates do not guarantee future performance.', styles['Italic']))
    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    record = ReportRecord(
        user_id=user.id,
        portfolio_id=portfolio.id,
        report_type='portfolio_intelligence',
        format='pdf',
        title=f'{portfolio.name} — Intelligence Report',
        summary_json=json.dumps({
            'total_value': summary['total_value'],
            'currency': summary['currency'],
            'risk_score': risk.get('risk_score'),
            'holdings_count': len(summary['holdings']),
        }),
        created_at=now,
    )
    db.add(record)
    db.commit()
    return pdf_bytes, record
