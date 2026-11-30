import React from 'react';
import AgriculturalCard from './AgriculturalCard';

function formatInr(value) {
  const num = Number(value || 0);
  return `₹${Math.round(num).toLocaleString('en-IN')}`;
}

function KpiTile({ labelTa, labelEn, value, subtext, tone = 'green' }) {
  const tones = {
    green: 'bg-agri-cream-100 border-agri-green-800/25 text-agri-green-950',
    forest: 'bg-agri-green-900 border-agri-green-800 text-agri-cream-50',
    amber: 'bg-amber-50 border-amber-400/50 text-amber-950',
    red: 'bg-red-50 border-red-300 text-red-950',
  };
  const cls = tones[tone] || tones.green;
  const subCls = tone === 'forest' ? 'text-agri-green-200' : 'opacity-80';

  return (
    <div className={`rounded-2xl border-2 p-4 sm:p-5 shadow-sm ${cls}`}>
      <div className={`text-xs sm:text-sm font-bold uppercase tracking-wide ${subCls}`}>
        {labelTa} • {labelEn}
      </div>
      <div className="text-2xl sm:text-3xl font-extrabold mt-2 tracking-tight">
        {value}
      </div>
      {subtext && <div className={`text-xs sm:text-sm mt-1.5 font-medium ${subCls}`}>{subtext}</div>}
    </div>
  );
}

function SectionPanel({ title, subtitle, badge, children }) {
  return (
    <div className="bg-white border-2 border-agri-green-800/20 rounded-2xl p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-agri-green-800/15">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-agri-green-950">{title}</h2>
          {subtitle && <p className="text-sm text-agri-green-800/80 mt-0.5">{subtitle}</p>}
        </div>
        {badge && (
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-agri-green-100 text-agri-green-900 border border-agri-green-300 uppercase">
            {badge}
          </span>
        )}
      </div>
      {children}
    </div>
  );
}

const CARD_BELONGS_TO_VIEW = {
  overview: ['farm_memory', 'financial_summary', 'help'],
  advisory: ['crop_advisory_rag', 'crop_info', 'fertilizer_calc', 'yield_calc', 'water_calc', 'advisory_catalog'],
  weather: ['weather', 'confirmation_request'],
  market: ['market_price'],
  expenses: ['expense_ledger', 'financial_transaction', 'confirmation_request', 'cancelled'],
  revenue: ['revenue_ledger', 'financial_transaction', 'confirmation_request', 'cancelled'],
  profit: ['profit_analysis'],
};

export default function DashboardViews({
  activeView = 'overview',
  snapshot = null,
  currentCard = null,
  pendingConfirmation = false,
  loadingSnapshot = false,
}) {
  const memory = snapshot?.memory || {};
  const profile = memory.profile || {};
  const plots = memory.plots || [];
  const expenses = snapshot?.expenses || {};
  const revenue = snapshot?.revenue || {};
  const revSummary = revenue.payment_summary || {};
  const profit = snapshot?.profit || {};
  const realized = profit.realized_summary || {};
  const cropBreakdown = profit.crop_breakdown || [];
  const cropChart = profit.charts?.crop_comparison || [];
  const weather = snapshot?.weather || null;
  const market = snapshot?.market || {};
  const advisoryTopics = snapshot?.advisory_topics || [];
  const interactions = snapshot?.recent_interactions || [];
  const dateLabel = snapshot?.filters?.date_label_en || 'Last 30 Days';

  const cardType = currentCard?.type;
  const isUrgentCard = Boolean(
    pendingConfirmation ||
    cardType === 'confirmation_request' ||
    cardType === 'clarification' ||
    cardType === 'cancelled'
  );
  const showActiveCard = Boolean(
    currentCard &&
    (isUrgentCard || (CARD_BELONGS_TO_VIEW[activeView] || []).includes(cardType))
  );

  return (
    <div className="space-y-5">
      {/* Contextual Active Tool Result Card */}
      {showActiveCard && (
        <div>
          <AgriculturalCard card={currentCard} pendingConfirmation={pendingConfirmation} />
        </div>
      )}

      {loadingSnapshot && !snapshot && (
        <div className="bg-agri-cream-100 border-2 border-agri-green-700/20 rounded-2xl p-6 text-base font-semibold text-agri-green-900">
          பண்ணை தரவுகள் ஏற்றப்படுகின்றன... Loading verified farm records...
        </div>
      )}

      {/* ==================== 1. OVERVIEW VIEW ==================== */}
      {activeView === 'overview' && (
        <div className="space-y-5">
          <SectionPanel
            title="🏡 உங்கள் பண்ணை சுயவிவரம் • Your Farm Profile"
            subtitle="Persistent farm memory saved in SQLite Docker volume"
            badge={profile.is_configured ? 'PROFILE SAVED' : 'NOT SET'}
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-base">
              <div className="bg-agri-cream-50 border border-agri-green-700/20 rounded-xl p-3.5">
                <div className="text-xs font-bold uppercase text-agri-green-700">விவசாயி பெயர் / Farmer</div>
                <div className="text-lg font-bold text-agri-green-950 mt-1">
                  {profile.farmer_name || <span className="text-amber-800 font-medium text-sm">பதிவு இல்லை (Not set)</span>}
                </div>
              </div>
              <div className="bg-agri-cream-50 border border-agri-green-700/20 rounded-xl p-3.5">
                <div className="text-xs font-bold uppercase text-agri-green-700">இடம் / Location</div>
                <div className="text-lg font-bold text-agri-green-950 mt-1">
                  {profile.location_name || profile.district
                    ? `${profile.location_name || ''} ${profile.district ? `(${profile.district})` : ''}`.trim()
                    : <span className="text-amber-800 font-medium text-sm">பதிவு இல்லை (Not set)</span>}
                </div>
              </div>
              <div className="bg-agri-cream-50 border border-agri-green-700/20 rounded-xl p-3.5">
                <div className="text-xs font-bold uppercase text-agri-green-700">வயல்கள் / Farm Plots</div>
                <div className="text-lg font-bold text-agri-green-950 mt-1">
                  {plots.length > 0
                    ? `${plots.length} Plot(s) • ${plots.reduce((s, p) => s + Number(p.acreage || 0), 0).toFixed(1)} ac`
                    : <span className="text-amber-800 font-medium text-sm">வயல் இல்லை (None saved)</span>}
                </div>
              </div>
              <div className="bg-agri-cream-50 border border-agri-green-700/20 rounded-xl p-3.5">
                <div className="text-xs font-bold uppercase text-agri-green-700">பட்ஜெட் / Budget</div>
                <div className="text-lg font-bold text-agri-green-950 mt-1">
                  {profile.seasonal_budget != null
                    ? formatInr(profile.seasonal_budget)
                    : <span className="text-amber-800 font-medium text-sm">அமைக்கப்படவில்லை (Not set)</span>}
                </div>
              </div>
            </div>
            {!profile.is_configured && (
              <p className="text-sm text-agri-green-900 bg-agri-green-50 border border-agri-green-300 rounded-xl px-4 py-2.5 font-medium">
                🗣️ பேசி சேமிக்கவும் / Speak to set: &quot;என் பெயர் முத்து, ஊர் தஞ்சாவூர், 4 ஏக்கர் நெல் உள்ளது&quot; or &quot;My name is Muthu from Thanjavur&quot;
              </p>
            )}
          </SectionPanel>

          {/* Financial KPI Overview */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiTile
              labelTa="பண்ணை செலவு"
              labelEn="Farm Expenses"
              value={formatInr(expenses.total_amount)}
              subtext={`${expenses.record_count || 0} entries (${dateLabel})`}
              tone="green"
            />
            <KpiTile
              labelTa="விற்பனை வருவாய்"
              labelEn="Booked Sales"
              value={formatInr(realized.total_booked_revenue ?? revSummary.total_revenue)}
              subtext={`Cash in: ${formatInr(realized.total_realized_cash_received ?? revSummary.total_received)}`}
              tone="green"
            />
            <KpiTile
              labelTa="நிகர லாபம்"
              labelEn="Net Profit / Loss"
              value={formatInr(realized.total_booked_profit_loss)}
              subtext={realized.overall_margin_pct != null ? `Margin: ${realized.overall_margin_pct}%` : 'No sales yet'}
              tone={(realized.total_booked_profit_loss || 0) >= 0 ? 'forest' : 'red'}
            />
            <KpiTile
              labelTa="வரவேண்டிய பாக்கி"
              labelEn="Receivables"
              value={formatInr(revSummary.total_outstanding)}
              subtext="Unpaid buyer balances"
              tone={(revSummary.total_outstanding || 0) > 0 ? 'amber' : 'green'}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionPanel title="🌾 பதிவு செய்த வயல்கள் • Saved Farm Plots" badge={`${plots.length} PLOTS`}>
              {plots.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm sm:text-base border-collapse">
                    <thead>
                      <tr className="border-b-2 border-agri-green-800/20 text-agri-green-800">
                        <th className="py-2 pr-3 font-bold">Plot</th>
                        <th className="py-2 pr-3 font-bold">Crop</th>
                        <th className="py-2 pr-3 font-bold text-right">Acres</th>
                        <th className="py-2 font-bold">Sowing Date</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-agri-green-800/10">
                      {plots.map((p, idx) => (
                        <tr key={idx}>
                          <td className="py-2.5 pr-3 font-bold text-agri-green-950">{p.plot_name}</td>
                          <td className="py-2.5 pr-3 capitalize">{p.crop || 'Not set'}</td>
                          <td className="py-2.5 pr-3 text-right font-semibold">{p.acreage != null ? p.acreage : '—'}</td>
                          <td className="py-2.5 text-sm text-agri-green-800">{p.sowing_date || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-base text-agri-green-800/80 py-2">
                  இன்னும் வயல் விவரங்கள் சேர்க்கப்படவில்லை. &quot;கிழக்கு வயலில் 3 ஏக்கர் நெல் நட்டேன்&quot; என்று சொல்லுங்கள்.
                </p>
              )}
            </SectionPanel>

            <SectionPanel title="🗣️ குரல் கட்டளைகள் • Voice Commands Guide" badge="HANDS-FREE">
              <ul className="space-y-2.5 text-sm sm:text-base text-agri-green-950">
                <li className="bg-agri-cream-50 px-3.5 py-2.5 rounded-xl border border-agri-green-700/15">
                  <strong>🌤️ Weather:</strong> &quot;தஞ்சாவூர்ல இன்று மழை வருமா?&quot; / &quot;Open weather&quot;
                </li>
                <li className="bg-agri-cream-50 px-3.5 py-2.5 rounded-xl border border-agri-green-700/15">
                  <strong>📈 Market:</strong> &quot;தக்காளி மார்க்கெட் விலை என்ன?&quot; / &quot;Open market&quot;
                </li>
                <li className="bg-agri-cream-50 px-3.5 py-2.5 rounded-xl border border-agri-green-700/15">
                  <strong>🧾 Expenses:</strong> &quot;500 ரூபாய் உரம், 400 ரூபாய் கூலி செலவு&quot; / &quot;Last 7 days expenses&quot;
                </li>
                <li className="bg-agri-cream-50 px-3.5 py-2.5 rounded-xl border border-agri-green-700/15">
                  <strong>📊 Profit:</strong> &quot;என் மொத்த லாபம் எவ்வளவு?&quot; / &quot;Open profit&quot;
                </li>
              </ul>
            </SectionPanel>
          </div>

          {interactions.length > 0 && (
            <SectionPanel title="🕒 சமீபத்திய உரையாடல் • Recent Voice Log" badge={`${interactions.length} ITEMS`}>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {interactions.slice(0, 6).map((item, idx) => (
                  <div
                    key={idx}
                    className={`px-3.5 py-2 rounded-xl text-sm border ${
                      item.speaker === 'user'
                        ? 'bg-agri-cream-50 border-agri-green-700/20 text-agri-green-950'
                        : 'bg-agri-green-50 border-agri-green-600/30 text-agri-green-900'
                    }`}
                  >
                    <span className="font-bold uppercase text-xs mr-2">
                      {item.speaker === 'user' ? 'Farmer' : 'Vivasayi'}:
                    </span>
                    <span>{item.text}</span>
                  </div>
                ))}
              </div>
            </SectionPanel>
          )}
        </div>
      )}

      {/* ==================== 2. CROP ADVISORY VIEW ==================== */}
      {activeView === 'advisory' && (
        <div className="space-y-5">
          <SectionPanel
            title="🔬 சான்று அடிப்படையிலான பயிர் ஆலோசனை • Verified RAG Crop Knowledge"
            subtitle="Source-grounded advisories from TNAU Agritech Portal & Tamil Agri Dataset"
            badge={`${advisoryTopics.length} GUIDES`}
          >
            <div className="bg-agri-green-50 border border-agri-green-300 rounded-xl p-4 text-sm sm:text-base text-agri-green-950 font-medium">
              🗣️ <strong>Ask by voice:</strong> &quot;நெல் குலை நோய் தடுப்பு முறை என்ன?&quot;, &quot;2 ஏக்கர் நெல்லுக்கு எவ்வளவு உரம்?&quot;, or &quot;My tomato leaves have yellow curl&quot;
            </div>

            {advisoryTopics.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {advisoryTopics.map((topic) => (
                  <div
                    key={topic.id}
                    className="bg-agri-cream-50 border-2 border-agri-green-800/20 rounded-xl p-4 flex flex-col justify-between gap-2"
                  >
                    <div>
                      <span className="text-xs font-bold uppercase px-2.5 py-0.5 rounded-full bg-agri-green-800 text-agri-cream-50">
                        🌾 {topic.crop_ta} ({topic.crop})
                      </span>
                      <h3 className="text-base sm:text-lg font-bold text-agri-green-950 mt-2">
                        {topic.condition_name_ta}
                      </h3>
                      <p className="text-sm text-agri-green-800 font-medium">{topic.condition_name}</p>
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t border-agri-green-800/10 text-xs sm:text-sm">
                      <span className="text-agri-green-800 font-semibold">{topic.source_name}</span>
                      <a
                        href={topic.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-agri-green-700 font-bold underline"
                      >
                        Source ↗
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-base text-agri-green-800">No advisory guides matched the active crop filter.</p>
            )}
          </SectionPanel>
        </div>
      )}

      {/* ==================== 3. WEATHER VIEW ==================== */}
      {activeView === 'weather' && (
        <div className="space-y-5">
          {weather ? (
            <SectionPanel
              title={`🌤️ ${weather.location_name_ta || weather.location_name} வானிலை • Weather Snapshot`}
              subtitle={weather.is_stale ? `Cached ${weather.age_minutes}m ago (Stale) — ask weather by voice for live refresh` : `Open-Meteo cached ${weather.age_minutes ?? 0}m ago`}
              badge={weather.is_stale ? 'STALE CACHE' : 'FRESH CACHE'}
            >
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <KpiTile labelTa="வெப்பநிலை" labelEn="Temp" value={`${weather.temperature_c ?? '—'}°C`} tone="forest" />
                <KpiTile labelTa="மழை வாய்ப்பு" labelEn="Rain Prob" value={`${weather.rain_probability_pct ?? '—'}%`} tone="green" />
                <KpiTile labelTa="ஈரப்பதம்" labelEn="Humidity" value={`${weather.humidity_pct ?? '—'}%`} tone="green" />
                <KpiTile labelTa="காற்று" labelEn="Wind" value={`${weather.wind_kmh ?? '—'} km/h`} tone="green" />
              </div>
            </SectionPanel>
          ) : (
            <SectionPanel title="🌤️ வானிலை தகவல் • Weather Forecast" badge="ASK BY VOICE">
              <p className="text-base sm:text-lg text-agri-green-950 font-medium">
                இன்னும் எந்த ஊருக்கும் வானிலை பெறப்படவில்லை (No weather forecast cached yet).
              </p>
              <p className="text-sm sm:text-base text-agri-green-800 bg-agri-cream-100 px-4 py-3 rounded-xl border border-agri-green-700/20">
                🗣️ சொல்லுங்கள் / Say: &quot;தஞ்சாவூர்ல இன்று மழை வருமா?&quot; or &quot;What is the weather in Madurai?&quot;
              </p>
            </SectionPanel>
          )}
        </div>
      )}

      {/* ==================== 4. MARKET VIEW ==================== */}
      {activeView === 'market' && (
        <div className="space-y-5">
          <SectionPanel
            title="📈 வேளாண் சந்தை நிலவரம் • Mandi Market Comparison"
            subtitle={
              market.key_status === 'Key not set'
                ? `DATA_GOV_API_KEY: Key not set — showing attributed snapshot dated ${market.dataset_date || 'N/A'}`
                : 'Live AGMARKNET / data.gov.in commodity rates'
            }
            badge={market.key_status === 'Key not set' ? 'KEY NOT SET • DATED SNAPSHOT' : 'LIVE API'}
          >
            {market.key_status === 'Key not set' && (
              <div className="bg-amber-50 border-2 border-amber-400/60 text-amber-950 rounded-xl px-4 py-3 text-sm sm:text-base font-semibold">
                ⚠️ DATA_GOV_API_KEY: Key not set. Displaying attributed AGMARKNET snapshot dated{' '}
                <span className="underline">{market.dataset_date || 'N/A'}</span> (never fabricating live prices).
              </div>
            )}

            {Array.isArray(market.records) && market.records.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm sm:text-base border-collapse">
                  <thead>
                    <tr className="border-b-2 border-agri-green-800/20 text-agri-green-900">
                      <th className="py-2.5 pr-3 font-bold">பயிர் / Crop</th>
                      <th className="py-2.5 pr-3 font-bold">சந்தை / Market</th>
                      <th className="py-2.5 pr-3 font-bold">மாவட்டம் / District</th>
                      <th className="py-2.5 pr-3 font-bold">வகை / Variety</th>
                      <th className="py-2.5 pr-3 font-bold text-right">₹ / Quintal</th>
                      <th className="py-2.5 pr-3 font-bold text-right">₹ / Kg</th>
                      <th className="py-2.5 font-bold">தேதி / Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/10">
                    {market.records.map((rec, idx) => (
                      <tr key={idx} className="hover:bg-agri-cream-50">
                        <td className="py-2.5 pr-3 font-bold capitalize text-agri-green-950">{rec.commodity}</td>
                        <td className="py-2.5 pr-3 font-semibold">{rec.market}</td>
                        <td className="py-2.5 pr-3">{rec.district}</td>
                        <td className="py-2.5 pr-3 text-sm">{rec.variety || 'FAQ'}</td>
                        <td className="py-2.5 pr-3 text-right font-extrabold text-agri-green-900">
                          {formatInr(rec.per_quintal?.modal ?? rec.modal_price)}
                        </td>
                        <td className="py-2.5 pr-3 text-right font-bold text-agri-green-800">
                          ₹{Number(rec.per_kg?.modal || 0).toFixed(2)}
                        </td>
                        <td className="py-2.5 text-sm">{rec.arrival_date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-base text-agri-green-800">
                இந்த வடிகட்டலுக்கு சந்தை விலை பதிவுகள் இல்லை. &quot;Clear filters&quot; அல்லது &quot;தக்காளி விலை என்ன?&quot; என்று கேட்கவும்.
              </p>
            )}
          </SectionPanel>
        </div>
      )}

      {/* ==================== 5. EXPENSES VIEW ==================== */}
      {activeView === 'expenses' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <KpiTile
              labelTa="மொத்த செலவு"
              labelEn="Total Farm Expenses"
              value={formatInr(expenses.total_amount)}
              subtext={dateLabel}
              tone="forest"
            />
            <KpiTile
              labelTa="பதிவுகள்"
              labelEn="Expense Entries"
              value={String(expenses.record_count || 0)}
              subtext="Isolated from household scope"
              tone="green"
            />
            <KpiTile
              labelTa="முதன்மை செலவு வகை"
              labelEn="Top Category"
              value={expenses.category_summary?.[0]?.category || 'None'}
              subtext={
                expenses.category_summary?.[0]
                  ? `${formatInr(expenses.category_summary[0].total)} (${expenses.category_summary[0].percentage}%)`
                  : 'No categories yet'
              }
              tone="green"
            />
          </div>

          {Array.isArray(expenses.category_summary) && expenses.category_summary.length > 0 && (
            <SectionPanel title="📊 வகை வாரியான செலவு • Expense Breakdown Chart" badge="BACKEND COMPUTED">
              <div className="space-y-3">
                {expenses.category_summary.map((cat, idx) => (
                  <div key={idx} className="space-y-1">
                    <div className="flex justify-between text-sm sm:text-base font-bold text-agri-green-950 capitalize">
                      <span>{cat.category}</span>
                      <span>
                        {formatInr(cat.total)} ({cat.percentage}%)
                      </span>
                    </div>
                    <div className="w-full h-3.5 bg-agri-cream-200 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-agri-green-700 rounded-full transition-all duration-500"
                        style={{ width: `${Math.min(100, Math.max(4, Number(cat.percentage || 0)))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </SectionPanel>
          )}

          <SectionPanel title="🧾 செலவுப் பட்டியல் • Farm Expense Ledger" badge={`${expenses.rows?.length || 0} RECORDS`}>
            {Array.isArray(expenses.rows) && expenses.rows.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm sm:text-base border-collapse">
                  <thead>
                    <tr className="border-b-2 border-agri-green-800/20 text-agri-green-900">
                      <th className="py-2.5 pr-3 font-bold">#</th>
                      <th className="py-2.5 pr-3 font-bold">தேதி / Date</th>
                      <th className="py-2.5 pr-3 font-bold">விவரம் / Item</th>
                      <th className="py-2.5 pr-3 font-bold">வகை / Category</th>
                      <th className="py-2.5 pr-3 font-bold">பயிர் / Crop</th>
                      <th className="py-2.5 font-bold text-right">தொகை / Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/10">
                    {expenses.rows.map((row) => (
                      <tr key={row.id} className="hover:bg-agri-cream-50">
                        <td className="py-2.5 pr-3 text-xs font-bold text-agri-green-700">#{row.id}</td>
                        <td className="py-2.5 pr-3">{row.transaction_date || (row.timestamp || '').slice(0, 10)}</td>
                        <td className="py-2.5 pr-3 font-bold text-agri-green-950">{row.item}</td>
                        <td className="py-2.5 pr-3 capitalize">{row.category}</td>
                        <td className="py-2.5 pr-3 capitalize">{row.crop || '—'}</td>
                        <td className="py-2.5 text-right font-extrabold text-agri-green-900">{formatInr(row.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-base text-agri-green-800">
                இந்த கால அளவில் செலவுப் பதிவுகள் இல்லை. &quot;500 ரூபாய் உரம் செலவு&quot; என்று பேசிப் பதிவு செய்யலாம்.
              </p>
            )}
          </SectionPanel>
        </div>
      )}

      {/* ==================== 6. REVENUE VIEW ==================== */}
      {activeView === 'revenue' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <KpiTile
              labelTa="மொத்த விற்பனை"
              labelEn="Total Billed Sales"
              value={formatInr(revSummary.total_revenue)}
              subtext={`${revSummary.sale_count || 0} sale(s) (${dateLabel})`}
              tone="forest"
            />
            <KpiTile
              labelTa="பெற்ற பணம்"
              labelEn="Cash Received"
              value={formatInr(revSummary.total_received)}
              subtext={`Collection: ${revSummary.collection_rate_pct || 0}%`}
              tone="green"
            />
            <KpiTile
              labelTa="பாக்கித் தொகை"
              labelEn="Outstanding Balance"
              value={formatInr(revSummary.total_outstanding)}
              subtext="Say 'Show unpaid only' to filter"
              tone={(revSummary.total_outstanding || 0) > 0 ? 'amber' : 'green'}
            />
          </div>

          <SectionPanel title="💵 விற்பனை & பணவரவுப் பட்டியல் • Sales & Revenue Ledger" badge={`${revenue.rows?.length || 0} SALES`}>
            {Array.isArray(revenue.rows) && revenue.rows.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm sm:text-base border-collapse">
                  <thead>
                    <tr className="border-b-2 border-agri-green-800/20 text-agri-green-900">
                      <th className="py-2.5 pr-3 font-bold">#</th>
                      <th className="py-2.5 pr-3 font-bold">தேதி / Date</th>
                      <th className="py-2.5 pr-3 font-bold">பயிர் / Crop</th>
                      <th className="py-2.5 pr-3 font-bold">அளவு / Qty</th>
                      <th className="py-2.5 pr-3 font-bold">வாங்கியவர் / Buyer</th>
                      <th className="py-2.5 pr-3 font-bold text-right">மொத்தம் / Total</th>
                      <th className="py-2.5 pr-3 font-bold text-right">பாக்கி / Balance</th>
                      <th className="py-2.5 font-bold">நிலை / Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/10">
                    {revenue.rows.map((s) => (
                      <tr key={s.id} className="hover:bg-agri-cream-50">
                        <td className="py-2.5 pr-3 text-xs font-bold text-agri-green-700">#{s.id}</td>
                        <td className="py-2.5 pr-3">{s.sale_date}</td>
                        <td className="py-2.5 pr-3 font-bold capitalize text-agri-green-950">{s.crop}</td>
                        <td className="py-2.5 pr-3">
                          {s.quantity_value != null ? `${s.quantity_value} ${s.quantity_unit || ''}` : '—'}
                        </td>
                        <td className="py-2.5 pr-3">{s.buyer || '—'}</td>
                        <td className="py-2.5 pr-3 text-right font-bold">{formatInr(s.total_amount)}</td>
                        <td className="py-2.5 pr-3 text-right font-bold text-amber-800">{formatInr(s.outstanding_balance)}</td>
                        <td className="py-2.5">
                          <span
                            className={`text-xs font-bold px-2.5 py-1 rounded-full uppercase ${
                              s.payment_status === 'paid'
                                ? 'bg-emerald-100 text-emerald-900'
                                : 'bg-amber-100 text-amber-900'
                            }`}
                          >
                            {s.payment_status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-base text-agri-green-800">
                விற்பனைப் பதிவுகள் இல்லை. &quot;10 மூட்டை நெல் 15000 ரூபாய்க்கு விற்றேன்&quot; என்று பதிவு செய்யலாம்.
              </p>
            )}
          </SectionPanel>
        </div>
      )}

      {/* ==================== 7. PROFIT VIEW ==================== */}
      {activeView === 'profit' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiTile
              labelTa="நிகர லாபம் / நஷ்டம்"
              labelEn="Net Booked P&L"
              value={formatInr(realized.total_booked_profit_loss)}
              subtext={realized.overall_margin_pct != null ? `Margin: ${realized.overall_margin_pct}%` : 'No sales yet'}
              tone={(realized.total_booked_profit_loss || 0) >= 0 ? 'forest' : 'red'}
            />
            <KpiTile
              labelTa="பணப்புழக்கம்"
              labelEn="Realized Cash Flow"
              value={formatInr(realized.total_realized_cash_flow)}
              subtext={`Cash in ${formatInr(realized.total_realized_cash_received)} - Cost`}
              tone="green"
            />
            <KpiTile
              labelTa="மொத்த செலவு"
              labelEn="Total Farm Cost"
              value={formatInr(realized.total_expenses)}
              subtext={dateLabel}
              tone="green"
            />
            <KpiTile
              labelTa="வரவேண்டிய பாக்கி"
              labelEn="Receivables"
              value={formatInr(realized.total_outstanding_payments)}
              subtext="Not yet realized cash"
              tone={(realized.total_outstanding_payments || 0) > 0 ? 'amber' : 'green'}
            />
          </div>

          {cropChart.length > 0 && (
            <SectionPanel title="📊 பயிர் வருவாய் vs செலவு • Revenue vs Expense Chart" badge="CROP COMPARISON">
              <div className="space-y-3">
                {cropChart.map((bar, idx) => (
                  <div key={idx} className="space-y-1.5">
                    <div className="flex flex-wrap justify-between text-sm sm:text-base font-bold text-agri-green-950 capitalize">
                      <span>{bar.crop}</span>
                      <span>
                        Sales {formatInr(bar.revenue)} • Cost {formatInr(bar.expenses)} • P&L {formatInr(bar.profit)}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div className="h-3.5 bg-agri-cream-200 rounded-full overflow-hidden" title="Expenses">
                        <div className="h-full bg-amber-600 rounded-full" style={{ width: `${Math.max(4, bar.exp_pct || 0)}%` }} />
                      </div>
                      <div className="h-3.5 bg-agri-cream-200 rounded-full overflow-hidden" title="Revenue">
                        <div className="h-full bg-agri-green-700 rounded-full" style={{ width: `${Math.max(4, bar.rev_pct || 0)}%` }} />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </SectionPanel>
          )}

          <SectionPanel
            title="📉 பயிர் வாரியான லாப நஷ்டம் • Crop-Wise Profit & Break-Even Analysis"
            subtitle="Calculated strictly by deterministic backend math; projected proceeds kept separate from realized income"
            badge={`${cropBreakdown.length} CROPS`}
          >
            {Array.isArray(cropBreakdown) && cropBreakdown.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm sm:text-base border-collapse">
                  <thead>
                    <tr className="border-b-2 border-agri-green-800/20 text-agri-green-900">
                      <th className="py-2.5 pr-3 font-bold">பயிர் / Crop</th>
                      <th className="py-2.5 pr-3 font-bold text-right">செலவு / Cost</th>
                      <th className="py-2.5 pr-3 font-bold text-right">விற்பனை / Sales</th>
                      <th className="py-2.5 pr-3 font-bold text-right">லாபம் / Profit</th>
                      <th className="py-2.5 pr-3 font-bold text-right">Margin %</th>
                      <th className="py-2.5 font-bold text-right">Break-Even</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/10">
                    {cropBreakdown.map((c, idx) => (
                      <tr key={idx} className="hover:bg-agri-cream-50">
                        <td className="py-2.5 pr-3 font-bold capitalize text-agri-green-950">{c.crop}</td>
                        <td className="py-2.5 pr-3 text-right">{formatInr(c.expenses)}</td>
                        <td className="py-2.5 pr-3 text-right">{formatInr(c.booked_revenue)}</td>
                        <td className={`py-2.5 pr-3 text-right font-extrabold ${c.booked_profit >= 0 ? 'text-agri-green-800' : 'text-red-700'}`}>
                          {formatInr(c.booked_profit)}
                        </td>
                        <td className="py-2.5 pr-3 text-right font-bold">{c.margin_pct != null ? `${c.margin_pct}%` : '—'}</td>
                        <td className="py-2.5 text-right text-sm">
                          {c.break_even_per_unit != null
                            ? `₹${c.break_even_per_unit}/${c.break_even_unit_label || 'unit'}`
                            : (c.has_missing_costs ? 'Cost not recorded' : '—')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-base text-agri-green-800">
                லாப நஷ்ட கணக்கீட்டிற்கு செலவு அல்லது விற்பனைப் பதிவுகள் தேவை.
              </p>
            )}
          </SectionPanel>
        </div>
      )}
    </div>
  );
}
