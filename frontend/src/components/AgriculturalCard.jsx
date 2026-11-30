import React from 'react';

export default function AgriculturalCard({ card, pendingConfirmation = false }) {
  if (!card || !card.data) return null;

  const { type, title, badge, data } = card;

  return (
    <div className="w-full bg-agri-green-900 border-2 border-agri-green-700/80 rounded-2xl p-5 shadow-xl text-agri-cream-50 text-sm sm:text-base transition-all duration-300">
      {/* Card Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-agri-green-700/60 mb-4">
        <h3 className="text-base sm:text-lg font-bold text-agri-cream-50 tracking-wide flex items-center gap-2">
          {type === 'weather' && '🌤️'}
          {type === 'market_price' && '📈'}
          {type === 'fertilizer_calc' && '🌱'}
          {type === 'yield_calc' && '🌾'}
          {type === 'water_calc' && '💧'}
          {type === 'crop_info' && '🌿'}
          {type === 'crop_advisory_rag' && '🔬'}
          {type === 'advisory_catalog' && '📚'}
          {type === 'financial_transaction' && '💰'}
          {type === 'expense_ledger' && '🧾'}
          {type === 'revenue_ledger' && '💵'}
          {type === 'profit_analysis' && '📉'}
          {type === 'farm_memory' && '🧠'}
          {type === 'confirmation_request' && '⚠️'}
          {type === 'financial_summary' && '📊'}
          {type === 'clarification' && '❓'}
          {type === 'cancelled' && '🛑'}
          {type === 'help' && '🌾'}
          <span>{title}</span>
        </h3>
        {badge && (
          <span
            className={`text-xs font-bold px-3 py-1 rounded-full uppercase tracking-wider shrink-0 ${
              pendingConfirmation || type === 'confirmation_request'
                ? 'bg-amber-400/25 text-amber-200 border border-amber-400/60 animate-pulse'
                : 'bg-agri-green-800 text-agri-cream-100 border border-agri-green-600'
            }`}
          >
            {badge}
          </span>
        )}
      </div>

      {/* Weather Card */}
      {type === 'weather' && (
        <div className="space-y-2.5 text-xs">
          {/* Stale vs Live Banner */}
          {data.is_stale ? (
            <div className="bg-amber-500/20 border border-amber-500/40 rounded-lg px-2.5 py-1.5 flex items-center justify-between text-[10px] text-amber-200">
              <span className="font-semibold flex items-center gap-1">
                ⚠️ பழைய வானிலை (Stale Cache)
              </span>
              <span className="opacity-80">{data.source_badge}</span>
            </div>
          ) : (
            <div className="flex items-center justify-between text-[10px] text-agri-green-300 px-1">
              <span className="font-semibold">
                📍 {data.location_name_ta || data.location_name} {data.district ? `(${data.district})` : ''}
              </span>
              {data.cached_at && (
                <span className="text-[9px] text-agri-green-400">
                  {data.is_live ? '🟢 Live Forecast' : '📦 Fresh Cache'}
                </span>
              )}
            </div>
          )}

          {/* Main Current Weather Box */}
          <div className="flex items-center justify-between bg-agri-green-900/40 p-2.5 rounded-xl border border-agri-green-700/30">
            <div className="flex items-center gap-2.5">
              <span className="text-3xl">{data.weather_icon || '🌤️'}</span>
              <div>
                <div className="text-2xl font-bold text-amber-200 leading-none">
                  {Math.round(data.temperature)}°C
                </div>
                <div className="text-[11px] text-agri-cream-200/90 font-medium mt-1">
                  {data.weather_desc_ta}
                </div>
                <div className="text-[9px] text-agri-green-300/80">
                  {data.weather_desc_en}
                </div>
              </div>
            </div>
            <div className="text-right space-y-0.5 text-[11px] text-agri-green-200">
              <div>
                🌧️ மழை: <span className="font-semibold text-agri-cream-100">{data.rain_probability}%</span>
                {data.precipitation_sum > 0 && <span className="text-[9px] ml-1">({data.precipitation_sum}mm)</span>}
              </div>
              <div>💧 ஈரப்பதம்: <span className="font-semibold text-agri-cream-100">{data.humidity}%</span></div>
              <div>💨 காற்று: <span className="font-semibold text-agri-cream-100">{data.wind_speed} km/h</span></div>
            </div>
          </div>

          {/* Granular Farming Implications */}
          {data.implications ? (
            <div className="space-y-1.5">
              {/* Spraying Implication */}
              <div
                className={`rounded-xl p-2 border ${
                  data.implications.spray?.status === 'unsafe'
                    ? 'bg-red-950/40 border-red-500/40 text-red-100'
                    : data.implications.spray?.status === 'warning'
                    ? 'bg-amber-950/40 border-amber-500/40 text-amber-100'
                    : 'bg-emerald-950/40 border-emerald-500/40 text-emerald-100'
                }`}
              >
                <span className="text-[10px] uppercase font-bold tracking-wider block mb-0.5">
                  🚜 மருந்து / உர தெளிப்பு (Spraying):
                </span>
                <p className="text-[11px] leading-snug">{data.implications.spray?.advice_ta}</p>
              </div>

              {/* Irrigation & Harvest Implications */}
              <div className="grid grid-cols-1 gap-1.5">
                <div className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl p-2">
                  <span className="text-[10px] uppercase font-bold text-blue-300 tracking-wider block mb-0.5">
                    💧 பாசன ஆலோசனை (Irrigation):
                  </span>
                  <p className="text-[11px] text-agri-cream-100 leading-snug">
                    {data.implications.irrigation?.advice_ta}
                  </p>
                </div>
                <div className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl p-2">
                  <span className="text-[10px] uppercase font-bold text-amber-300 tracking-wider block mb-0.5">
                    🌾 அறுவடை & களம் (Harvesting):
                  </span>
                  <p className="text-[11px] text-agri-cream-100 leading-snug">
                    {data.implications.harvest?.advice_ta}
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="bg-agri-green-900/60 border border-agri-green-700/50 rounded-xl p-2.5">
              <span className="text-[10px] uppercase font-bold text-emerald-300 tracking-wider block mb-0.5">
                💡 விவசாய வழிகாட்டுதல் (Advisory):
              </span>
              <p className="text-[11px] text-agri-cream-100 leading-snug">
                {data.advisory_ta}
              </p>
            </div>
          )}

          {/* 7-Day Forecast Strip */}
          {data.forecast && data.forecast.length > 0 && (
            <div className="pt-1">
              <span className="text-[9px] uppercase font-bold text-agri-green-300 tracking-wider block mb-1.5">
                📅 {data.forecast.length}-நாள் வானிலை முன்னறிவிப்பு (Forecast):
              </span>
              <div className="flex overflow-x-auto gap-1.5 pb-1">
                {data.forecast.map((day, idx) => (
                  <div
                    key={idx}
                    className="min-w-[68px] shrink-0 bg-agri-green-900/60 border border-agri-green-700/40 rounded-xl p-1.5 text-center"
                  >
                    <div className="text-[9px] text-agri-green-300 font-medium">
                      {day.date && day.date.length >= 10 ? day.date.slice(5) : day.date}
                    </div>
                    <div className="text-base my-0.5">{day.icon || '⛅'}</div>
                    <div className="text-[10px] font-bold text-amber-200">
                      {Math.round(day.max_temp)}° <span className="text-agri-green-300/80 font-normal">{Math.round(day.min_temp)}°</span>
                    </div>
                    <div className="text-[9px] text-blue-300 mt-0.5">
                      🌧️ {day.rain_prob}%
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Market Price & AGMARKNET Comparison Card */}
      {type === 'market_price' && (
        <div className="space-y-2.5 text-xs">
          {/* Truthful Source & API Key Status Banner */}
          {!data.is_live ? (
            <div className="bg-amber-500/15 border border-amber-500/40 rounded-lg px-2.5 py-1.5 flex items-center justify-between text-[10px] text-amber-200 gap-2">
              <span className="font-semibold">
                {data.api_key_status === 'Key not set'
                  ? '🔑 API Key not set • பதிவிறக்க தரவு'
                  : `⚠️ ${data.api_key_status}`}
              </span>
              <span className="font-mono text-[9px] shrink-0 bg-amber-950/60 px-1.5 py-0.5 rounded">
                தேதி: {data.dataset_date}
              </span>
            </div>
          ) : (
            <div className="flex items-center justify-between text-[10px] text-emerald-300 px-1">
              <span className="font-semibold">🟢 AGMARKNET Live (data.gov.in)</span>
              <span>📅 {data.arrival_date || data.dataset_date}</span>
            </div>
          )}

          {/* Primary Highlighted Market Box */}
          {data.modal_price > 0 && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 p-3 rounded-xl space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold text-agri-cream-100">
                    {data.mandi_ta}
                  </div>
                  <div className="text-[10px] text-agri-green-300/90">
                    {data.district ? `${data.district} • ` : ''}{data.variety} ({data.grade || 'FAQ'})
                  </div>
                </div>
                <span className="text-[9px] px-1.5 py-0.5 rounded bg-agri-green-800/80 text-agri-green-200 shrink-0">
                  📅 {data.arrival_date || data.dataset_date}
                </span>
              </div>

              {/* Normalized Dual Unit Readout: Quintal & Kg */}
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div className="bg-agri-green-950/60 border border-agri-green-700/30 rounded-lg p-2">
                  <div className="text-[9px] uppercase text-agri-green-300">குவிண்டால் (100 Kg)</div>
                  <div className="text-lg font-bold text-amber-200">
                    ₹{(data.per_quintal?.modal ?? data.modal_price)?.toLocaleString()}
                  </div>
                  <div className="text-[9px] text-agri-cream-200/70">
                    ₹{(data.per_quintal?.min ?? data.min_price)?.toLocaleString()} – ₹{(data.per_quintal?.max ?? data.max_price)?.toLocaleString()}
                  </div>
                </div>
                <div className="bg-agri-green-950/60 border border-agri-green-700/30 rounded-lg p-2">
                  <div className="text-[9px] uppercase text-agri-green-300">கிலோ (1 Kg)</div>
                  <div className="text-lg font-bold text-emerald-300">
                    ₹{data.per_kg?.modal ?? (data.modal_price / 100).toFixed(2)}
                  </div>
                  <div className="text-[9px] text-agri-cream-200/70">
                    ₹{data.per_kg?.min ?? (data.min_price / 100).toFixed(2)} – ₹{data.per_kg?.max ?? (data.max_price / 100).toFixed(2)}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Automatic Cross-Market Comparison Table */}
          {data.comparison_rows && data.comparison_rows.length > 0 && (
            <div className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl overflow-hidden">
              <div className="px-2.5 py-1.5 bg-agri-green-950/60 border-b border-agri-green-700/40 flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase text-emerald-300 tracking-wider">
                  📊 சந்தை விலை ஒப்பீட்டு அட்டவணை (Comparison Table)
                </span>
                <span className="text-[9px] text-agri-green-300">
                  {data.comparison_rows.length} சந்தைகள்
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-agri-green-950/40 text-agri-green-300 border-b border-agri-green-800/60">
                      <th className="py-1.5 px-2 font-semibold">சந்தை / மாவட்டம்</th>
                      <th className="py-1.5 px-2 font-semibold">ரகம்</th>
                      <th className="py-1.5 px-2 font-semibold text-right">₹/Qtl</th>
                      <th className="py-1.5 px-2 font-semibold text-right">₹/Kg</th>
                      <th className="py-1.5 px-2 font-semibold text-right">தேதி</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/40">
                    {data.comparison_rows.map((row, idx) => {
                      const isBest = row.market === data.best_market && row.modal_price === Math.max(...data.comparison_rows.map(r => r.modal_price));
                      return (
                        <tr
                          key={idx}
                          className={isBest ? 'bg-emerald-900/30 text-emerald-100' : 'text-agri-cream-200'}
                        >
                          <td className="py-1.5 px-2">
                            <div className="font-semibold flex items-center gap-1">
                              {isBest && <span title="Highest Price">⭐</span>}
                              <span>{row.market}</span>
                            </div>
                            <div className="text-[9px] text-agri-green-300/80">{row.district}</div>
                          </td>
                          <td className="py-1.5 px-2 text-[9px] text-agri-cream-200/90">
                            {row.variety}
                          </td>
                          <td className="py-1.5 px-2 text-right font-bold text-amber-200 whitespace-nowrap">
                            ₹{row.per_quintal?.modal?.toLocaleString()}
                          </td>
                          <td className="py-1.5 px-2 text-right font-semibold text-emerald-300 whitespace-nowrap">
                            ₹{row.per_kg?.modal}
                          </td>
                          <td className="py-1.5 px-2 text-right text-[9px] text-agri-green-300 whitespace-nowrap">
                            {row.arrival_date}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Market Advisory & Attribution */}
          <div className="bg-agri-green-900/60 border border-agri-green-700/50 rounded-xl p-2.5 space-y-1.5">
            <p className="text-[11px] text-agri-cream-100 leading-snug">
              {data.advisory_ta}
            </p>
            {data.source_url && (
              <div className="pt-1 border-t border-agri-green-700/30 flex items-center justify-between text-[9px] text-agri-green-300">
                <span className="truncate">{data.source_name || 'AGMARKNET / data.gov.in'}</span>
                <a
                  href={data.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-amber-300 hover:text-amber-200 underline shrink-0 ml-2"
                >
                  data.gov.in ↗
                </a>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Fertilizer Dosage Calculator Card */}
      {type === 'fertilizer_calc' && (
        <div className="space-y-2.5 text-xs">
          <div className="text-[11px] text-agri-green-200">
            பயிர்: <span className="font-bold text-agri-cream-100">{data.crop_ta} ({data.crop})</span> • பரப்பளவு: <span className="font-bold text-agri-cream-100">{data.acreage} ஏக்கர்</span>
          </div>

          {/* Dosage Chips */}
          <div className="grid grid-cols-3 gap-2">
            <div className="bg-agri-green-900/70 border border-agri-green-700/40 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-agri-green-300">யூரியா (Urea)</div>
              <div className="text-base font-bold text-amber-200 mt-0.5">{data.urea_kg} <span className="text-[10px] font-normal">kg</span></div>
            </div>
            <div className="bg-agri-green-900/70 border border-agri-green-700/40 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-agri-green-300">DAP</div>
              <div className="text-base font-bold text-amber-200 mt-0.5">{data.dap_kg} <span className="text-[10px] font-normal">kg</span></div>
            </div>
            <div className="bg-agri-green-900/70 border border-agri-green-700/40 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-agri-green-300">பொட்டாஷ் (MOP)</div>
              <div className="text-base font-bold text-amber-200 mt-0.5">{data.mop_kg} <span className="text-[10px] font-normal">kg</span></div>
            </div>
          </div>

          {/* Application Schedule */}
          <div className="bg-agri-green-900/60 border border-agri-green-700/50 rounded-xl p-2.5">
            <span className="text-[10px] uppercase font-bold text-emerald-300 tracking-wider block mb-0.5">
              📅 உரம் இடும் அட்டவணை:
            </span>
            <p className="text-[11px] text-agri-cream-100 leading-snug">
              {data.schedule_ta}
            </p>
          </div>
        </div>
      )}

      {/* Yield Estimate Card */}
      {type === 'yield_calc' && (
        <div className="space-y-2 text-xs">
          <div className="bg-agri-green-900/40 p-3 rounded-xl text-center">
            <div className="text-[11px] text-agri-green-300 font-medium">எதிர்பார்க்கப்படும் விளைச்சல்</div>
            <div className="text-xl font-bold text-amber-200 mt-1">{data.estimate_ta}</div>
            <div className="text-[10px] text-agri-cream-200/70 mt-0.5">{data.crop} ({data.acreage} Acres)</div>
          </div>
        </div>
      )}

      {/* Water Requirement Card */}
      {type === 'water_calc' && (
        <div className="space-y-2 text-xs">
          <div className="bg-agri-green-900/40 p-3 rounded-xl flex items-center justify-between">
            <div>
              <div className="text-[10px] uppercase text-agri-green-300">தினசரி நீர் தேவை</div>
              <div className="text-lg font-bold text-amber-200">{data.daily_liters?.toLocaleString()} லிட்டர்</div>
            </div>
            <div className="text-right">
              <div className="text-[10px] uppercase text-agri-green-300">{data.pump_hp} HP மோட்டார்</div>
              <div className="text-base font-bold text-emerald-300">{data.pumping_hours} மணி நேரம்</div>
            </div>
          </div>
        </div>
      )}

      {/* Crop Agronomy / Pest & Disease Card */}
      {type === 'crop_info' && (
        <div className="space-y-2.5 text-xs">
          <div className="text-[11px] text-agri-green-200 font-medium">
            பயிர்: <span className="font-bold text-agri-cream-100">{data.crop_ta} ({data.crop})</span> • {data.topic}
          </div>

          {data.pests && data.pests.length > 0 && (
            <div className="space-y-2">
              {data.pests.map((p, idx) => (
                <div key={idx} className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl p-2.5 space-y-1">
                  <div className="font-bold text-amber-200 text-[11px]">{p.name}</div>
                  <div className="text-[10px] text-agri-cream-200/80">அறிகுறி: {p.symptoms}</div>
                  <div className="text-[10px] text-emerald-300">🌱 இயற்கை தீர்வு: {p.organic_solution}</div>
                  {p.chemical_solution && (
                    <div className="text-[10px] text-blue-300">🧪 வேதியியல் தீர்வு: {p.chemical_solution}</div>
                  )}
                </div>
              ))}
            </div>
          )}

          {data.seasons_ta && (
            <div className="bg-agri-green-900/60 border border-agri-green-700/50 rounded-xl p-2.5">
              <span className="text-[10px] uppercase font-bold text-emerald-300 tracking-wider block mb-0.5">
                🌱 விதைப்பு பட்டங்கள்:
              </span>
              <p className="text-[11px] text-agri-cream-100">{data.seasons_ta}</p>
            </div>
          )}
        </div>
      )}

      {/* Source-Grounded Crop Advisory RAG Card */}
      {type === 'crop_advisory_rag' && (
        <div className="space-y-2.5 text-xs">
          {/* Metadata chips: Crop, Location, Growth stage */}
          <div className="flex flex-wrap items-center gap-1.5 pb-1">
            <span className="bg-agri-green-800/90 text-amber-200 border border-agri-green-600/50 px-2 py-0.5 rounded-md text-[10px] font-semibold">
              🌾 {data.crop_ta} ({data.crop})
            </span>
            <span className="bg-agri-green-800/90 text-agri-cream-100 border border-agri-green-600/50 px-2 py-0.5 rounded-md text-[10px] font-medium">
              📍 {data.location}
            </span>
            <span className="bg-agri-green-800/90 text-emerald-300 border border-agri-green-600/50 px-2 py-0.5 rounded-md text-[10px] font-medium">
              🌱 {data.growth_stage}
            </span>
          </div>

          {/* Condition diagnosis */}
          <div className="bg-agri-green-900/50 border border-agri-green-700/50 rounded-xl p-2.5">
            <div className="text-[10px] uppercase text-agri-green-300/80 font-bold tracking-wider">
              கண்டறியப்பட்ட பாதிப்பு (Identified Condition):
            </div>
            <div className="text-sm font-bold text-amber-200 mt-0.5">
              {data.condition_name_ta}
            </div>
            <div className="text-[10px] text-agri-cream-200/70 italic">
              {data.condition_name}
            </div>
            {data.symptoms_ta && (
              <p className="text-[11px] text-agri-cream-100 mt-1.5 leading-snug">
                <span className="font-semibold text-agri-cream-200">அறிகுறி:</span> {data.symptoms_ta}
              </p>
            )}
          </div>

          {/* Immediate Action: Organic Remedy */}
          {data.organic_remedy_ta && (
            <div className="bg-emerald-950/40 border border-emerald-600/40 rounded-xl p-2.5">
              <span className="text-[10px] uppercase font-bold text-emerald-300 tracking-wider flex items-center gap-1 mb-0.5">
                <span>🌱</span> உடனடி இயற்கை / உயிரியல் தீர்வு (Bio-Control):
              </span>
              <p className="text-[11px] text-emerald-100 leading-snug">
                {data.organic_remedy_ta}
              </p>
            </div>
          )}

          {/* Immediate Action: Approved Chemical Remedy */}
          {data.chemical_remedy_ta && (
            <div className="bg-blue-950/40 border border-blue-600/40 rounded-xl p-2.5">
              <span className="text-[10px] uppercase font-bold text-blue-300 tracking-wider flex items-center gap-1 mb-0.5">
                <span>🧪</span> பரிந்துரைக்கப்பட்ட ரசாயனம் (Approved Chemical):
              </span>
              <p className="text-[11px] text-blue-100 leading-snug">
                {data.chemical_remedy_ta}
              </p>
            </div>
          )}

          {/* Cultural practices */}
          {data.cultural_practices_ta && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/30 rounded-xl p-2.5">
              <span className="text-[10px] uppercase font-bold text-agri-green-300 tracking-wider block mb-0.5">
                🛡️ தடுப்பு மேலாண்மை (Prevention):
              </span>
              <p className="text-[11px] text-agri-cream-200 leading-snug">
                {data.cultural_practices_ta}
              </p>
            </div>
          )}

          {/* Evidence Sources & Attribution Links */}
          {data.sources && data.sources.length > 0 && (
            <div className="pt-1.5 border-t border-agri-green-700/30">
              <span className="text-[9px] uppercase font-bold text-agri-green-400 tracking-wider block mb-1">
                📚 சரிபார்க்கப்பட்ட ஆதாரங்கள் (Verified Sources):
              </span>
              <div className="space-y-1">
                {data.sources.map((src, idx) => (
                  <div key={idx} className="flex items-center justify-between text-[10px]">
                    <span className="text-agri-cream-200/90 font-medium truncate max-w-[200px]">
                      {src.title}
                    </span>
                    {src.url && (
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-amber-300 hover:text-amber-200 underline font-medium text-[9px] shrink-0 ml-2"
                      >
                        ஆதாரம் பார் ↗
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Confirmation Request Card (Location Disambiguation OR Financial Confirmation) */}
      {type === 'confirmation_request' && (
        <div className="space-y-2.5 text-xs">
          {data.ambiguous_location ? (
            <div className="bg-amber-500/10 border border-amber-500/30 p-3 rounded-xl space-y-2">
              <div className="text-[11px] text-amber-200 font-bold flex items-center gap-1.5">
                <span>📍 எந்த மாவட்டம்? ({data.ambiguous_location})</span>
              </div>
              <p className="text-[11px] text-agri-cream-100 leading-snug">
                {data.prompt_ta}
              </p>
              {data.candidates && data.candidates.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {data.candidates.map((cand, idx) => (
                    <span
                      key={idx}
                      className="px-2 py-1 rounded-lg bg-agri-green-900/70 border border-amber-500/30 text-[10px] text-amber-200 font-medium"
                    >
                      {cand.desc_ta || `${cand.district} (${cand.name})`}
                    </span>
                  ))}
                </div>
              )}
              <div className="pt-1.5 border-t border-amber-500/20 text-[10px] font-semibold text-amber-300">
                🗣️ மாவட்டத்தின் பெயரை மட்டும் வாய்மொழியாக சொல்லுங்கள்
              </div>
            </div>
          ) : data.is_batch && data.entries ? (
            <div className="bg-amber-500/10 border border-amber-500/30 p-3 rounded-xl space-y-2">
              <div className="flex items-center justify-between text-[11px] text-amber-200 font-bold">
                <span>⚠️ செலவுகள் உறுதிப்படுத்தல் ({data.entries.length} பதிவுகள்)</span>
                <span className="text-[10px] font-mono bg-amber-950/60 px-1.5 py-0.5 rounded">
                  📅 {data.transaction_date}
                </span>
              </div>

              <div className="overflow-x-auto rounded-lg border border-amber-500/20">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-amber-950/50 text-amber-200 border-b border-amber-500/20">
                      <th className="py-1 px-2">பொருள் (Item)</th>
                      <th className="py-1 px-2">பிரிவு</th>
                      <th className="py-1 px-2">பயிர்</th>
                      <th className="py-1 px-2 text-right">தொகை</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-amber-500/10">
                    {data.entries.map((entry, idx) => (
                      <tr key={idx} className="text-agri-cream-100">
                        <td className="py-1 px-2 font-medium">{entry.item}</td>
                        <td className="py-1 px-2 text-amber-200/80 uppercase text-[9px]">{entry.category}</td>
                        <td className="py-1 px-2 text-agri-green-300">{entry.crop || '—'}</td>
                        <td className="py-1 px-2 text-right font-bold text-amber-200">
                          ₹{Number(entry.amount)?.toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr className="bg-amber-950/60 border-t border-amber-500/30 font-bold text-amber-200">
                      <td colSpan={3} className="py-1.5 px-2">மொத்த கூட்டுத்தொகை (Total)</td>
                      <td className="py-1.5 px-2 text-right">₹{Number(data.batch_total)?.toLocaleString()}</td>
                    </tr>
                  </tfoot>
                </table>
              </div>

              <div className="pt-1 border-t border-amber-500/20 text-[11px] font-semibold text-amber-300">
                🗣️ வாய்மொழியாக உறுதிப்படுத்தவும்: <span className="underline">"ஆம் / சரி"</span> அல்லது <span className="underline">"வேண்டாம் / ரத்து"</span>
              </div>
            </div>
          ) : data.is_sale ? (
            <div className="bg-amber-500/10 border border-amber-500/30 p-3 rounded-xl space-y-2">
              <div className="flex items-center justify-between text-[11px] text-amber-200 font-bold">
                <span>⚠️ விற்பனை உறுதிப்படுத்தல் ({data.crop})</span>
                <span className="text-[10px] font-mono bg-amber-950/60 px-1.5 py-0.5 rounded">
                  📅 {data.sale_date}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[10px] bg-amber-950/40 p-2 rounded-lg">
                <div><span className="text-amber-200/70">வாங்குபவர்:</span> <span className="font-semibold text-agri-cream-100">{data.buyer}</span></div>
                <div><span className="text-amber-200/70">அளவு:</span> <span className="font-semibold text-agri-cream-100">{data.quantity_display}</span></div>
                <div><span className="text-amber-200/70">அலகு விலை:</span> <span className="font-semibold text-agri-cream-100">₹{Number(data.unit_price)?.toLocaleString()}</span></div>
                <div><span className="text-amber-200/70">மொத்த தொகை:</span> <span className="font-bold text-amber-200">₹{Number(data.total_amount)?.toLocaleString()}</span></div>
                <div><span className="text-emerald-300">பெற்றது:</span> <span className="font-bold text-emerald-200">₹{Number(data.received_amount)?.toLocaleString()}</span></div>
                <div><span className="text-red-300">பாக்கி:</span> <span className="font-bold text-red-200">₹{Number(data.outstanding_balance)?.toLocaleString()}</span></div>
              </div>
              <div className="pt-1 border-t border-amber-500/20 text-[11px] font-semibold text-amber-300">
                🗣️ வாய்மொழியாக உறுதிப்படுத்தவும்: <span className="underline">"ஆம் / சரி"</span> அல்லது <span className="underline">"வேண்டாம் / ரத்து"</span>
              </div>
            </div>
          ) : (
            <div className="bg-amber-500/10 border border-amber-500/30 p-3 rounded-xl space-y-1.5">
              <div className="text-[11px] text-amber-200 font-bold flex items-center gap-1.5">
                <span>⚠️ உறுதிப்படுத்தல் தேவை (Confirmation Required)</span>
              </div>
              <div className="text-xl font-bold text-agri-cream-100">
                ₹{Number(data.amount)?.toLocaleString()}
                <span className="text-xs font-normal text-amber-200 ml-1.5 uppercase">
                  ({data.type === 'sale' ? 'விற்பனை / Sale' : 'செலவு / Expense'})
                </span>
              </div>
              {data.crop && (
                <div className="text-[11px] text-agri-cream-200/90">
                  பயிர்: <span className="font-semibold text-agri-cream-100">{data.crop}</span>
                  {data.quantity ? ` • அளவு: ${data.quantity}` : ''}
                </div>
              )}
              <div className="pt-2 border-t border-amber-500/20 text-[11px] font-semibold text-amber-300">
                🗣️ வாய்மொழியாக உறுதிப்படுத்தவும்: <span className="underline">"ஆம் / சரி"</span> அல்லது <span className="underline">"வேண்டாம் / ரத்து"</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Financial Transaction Recorded Card */}
      {type === 'financial_transaction' && (
        <div className="space-y-2 text-xs">
          <div className="bg-emerald-500/10 border border-emerald-500/30 p-3 rounded-xl flex items-center justify-between">
            <div>
              <div className="text-[10px] uppercase text-emerald-300 font-bold">பதிவு செய்யப்பட்டது ✓</div>
              <div className="text-lg font-bold text-agri-cream-100 mt-0.5">
                ₹{Number(data.amount)?.toLocaleString()}
              </div>
              <div className="text-[10px] text-agri-cream-200/80">
                {data.type === 'sale' ? 'பயிர் விற்பனை' : 'செலவு'} {data.crop ? `(${data.crop})` : ''}
              </div>
            </div>
            <div className="text-right text-[10px] text-agri-green-300">
              ID #{data.id}
            </div>
          </div>
        </div>
      )}

      {/* Persistent Farm Memory Card (Profile, Plots, Budgets & History) */}
      {type === 'farm_memory' && data.profile && (
        <div className="space-y-2.5 text-xs">
          {data.action_note_ta && (
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl px-2.5 py-1.5 text-[11px] text-emerald-200">
              {data.action_note_ta}
            </div>
          )}

          {/* Farmer Profile (Honest: unset fields clearly shown as Not set) */}
          <div className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl p-2.5 space-y-2">
            <div className="text-[10px] font-bold uppercase text-emerald-300 tracking-wider">
              👤 விவசாயி சுயவிவரம் (Farmer Profile)
            </div>
            <div className="grid grid-cols-2 gap-1.5 text-[10px]">
              <div className="bg-agri-green-950/50 p-1.5 rounded-lg">
                <div className="text-[9px] text-agri-green-300/80">பெயர் (Name)</div>
                <div className={data.profile.farmer_name ? 'font-semibold text-agri-cream-100' : 'text-agri-cream-200/50 italic'}>
                  {data.profile.farmer_name || 'அமைக்கப்படவில்லை (Not set)'}
                </div>
              </div>
              <div className="bg-agri-green-950/50 p-1.5 rounded-lg">
                <div className="text-[9px] text-agri-green-300/80">ஊர் / மாவட்டம் (Location)</div>
                <div className={data.profile.location_name || data.profile.district ? 'font-semibold text-agri-cream-100' : 'text-agri-cream-200/50 italic'}>
                  {data.profile.location_name || data.profile.district
                    ? `${data.profile.location_name || ''} ${data.profile.district ? `(${data.profile.district})` : ''}`
                    : 'அமைக்கப்படவில்லை (Not set)'}
                </div>
              </div>
              <div className="bg-agri-green-950/50 p-1.5 rounded-lg">
                <div className="text-[9px] text-agri-green-300/80">பட்ஜெட் (Seasonal Budget)</div>
                <div className={data.profile.seasonal_budget !== null ? 'font-bold text-amber-200' : 'text-agri-cream-200/50 italic'}>
                  {data.profile.seasonal_budget !== null
                    ? `₹${Number(data.profile.seasonal_budget)?.toLocaleString()}`
                    : 'Not set'}
                </div>
              </div>
              <div className="bg-agri-green-950/50 p-1.5 rounded-lg">
                <div className="text-[9px] text-agri-green-300/80">மொழி (Language)</div>
                <div className={data.profile.preferred_language ? 'font-semibold text-agri-cream-100 uppercase' : 'text-agri-cream-200/50 italic'}>
                  {data.profile.preferred_language === 'ta' ? 'தமிழ் (ta)' : data.profile.preferred_language === 'en' ? 'English (en)' : 'Auto / Not set'}
                </div>
              </div>
            </div>

            {data.profile.preferences && Object.keys(data.profile.preferences).length > 0 && (
              <div className="flex flex-wrap gap-1 pt-0.5">
                {Object.entries(data.profile.preferences).map(([k, v]) => (
                  <span key={k} className="px-2 py-0.5 rounded-full bg-agri-green-800/80 border border-agri-green-600/40 text-[9px] text-emerald-200">
                    {k}: {String(v)}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Plots & Crops Table */}
          {data.plots && data.plots.length > 0 ? (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl overflow-hidden">
              <div className="px-2.5 py-1.5 bg-agri-green-950/60 border-b border-agri-green-700/40 flex items-center justify-between text-[10px]">
                <span className="font-bold uppercase text-amber-200 tracking-wider">
                  🌾 வயல்கள் & பயிர்கள் (Farm Plots)
                </span>
                {data.total_acreage !== null && (
                  <span className="text-agri-green-300">மொத்தம் {data.total_acreage} ஏக்கர்</span>
                )}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-agri-green-950/40 text-agri-green-300 border-b border-agri-green-800/60">
                      <th className="py-1.5 px-2">வயல்</th>
                      <th className="py-1.5 px-2">பயிர்</th>
                      <th className="py-1.5 px-2 text-right">ஏக்கர்</th>
                      <th className="py-1.5 px-2 text-right">விதைப்பு</th>
                      <th className="py-1.5 px-2 text-right">பட்ஜெட்</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/40">
                    {data.plots.map((plot) => (
                      <tr key={plot.id} className="text-agri-cream-200">
                        <td className="py-1.5 px-2 font-semibold">{plot.plot_name}</td>
                        <td className="py-1.5 px-2 capitalize">{plot.crop || '—'}</td>
                        <td className="py-1.5 px-2 text-right">{plot.acreage !== null ? plot.acreage : '—'}</td>
                        <td className="py-1.5 px-2 text-right text-[9px] whitespace-nowrap">{plot.sowing_date || '—'}</td>
                        <td className="py-1.5 px-2 text-right text-amber-200 whitespace-nowrap">
                          {plot.budget !== null ? `₹${Number(plot.budget)?.toLocaleString()}` : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="bg-agri-green-900/40 border border-agri-green-700/30 rounded-xl p-2.5 text-center text-[10px] text-agri-cream-200/70 italic">
              வயல் விவரங்கள் எதுவும் சேமிக்கப்படவில்லை (No plots saved)
            </div>
          )}

          {/* Farming History */}
          {data.recent_history && data.recent_history.length > 0 && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/30 rounded-xl p-2 space-y-1">
              <div className="text-[9px] uppercase font-bold text-agri-green-300">📜 சமீபத்திய சாகுபடி வரலாறு (Recent History):</div>
              {data.recent_history.slice(0, 4).map((h) => (
                <div key={h.id} className="text-[10px] text-agri-cream-200/90 flex items-center justify-between gap-2">
                  <span className="truncate">{h.activity}</span>
                  {h.crop && <span className="text-[9px] text-emerald-300 shrink-0">{h.crop}</span>}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Deterministic Profit Engine & Contextual Charts Card */}
      {type === 'profit_analysis' && data.realized_summary && (
        <div className="space-y-2.5 text-xs">
          {/* Missing Cost Honest Warning */}
          {data.realized_summary.missing_cost_crops && data.realized_summary.missing_cost_crops.length > 0 && (
            <div className="bg-amber-500/15 border border-amber-500/40 rounded-xl px-2.5 py-1.5 text-[10px] text-amber-200">
              ⚠️ செலவுப் பதிவு இல்லை ({data.realized_summary.missing_cost_crops.join(', ')}): பதிவு செய்யப்பட்ட செலவு ₹0 (கணக்குகள் ஊகிக்கப்படவில்லை).
            </div>
          )}

          {/* Realized Financial KPI Grid (Strictly Isolated from Projections & Household) */}
          <div className="bg-agri-green-950/60 border border-agri-green-700/40 rounded-xl p-2 space-y-1.5">
            <div className="flex items-center justify-between px-1">
              <span className="text-[9px] font-bold uppercase text-emerald-300 tracking-wider">
                ✓ உண்மையான பண்ணை கணக்கு (REALIZED FARM LEDGER)
              </span>
              <span className="text-[9px] text-agri-green-300/80">Farm Only</span>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <div className="bg-agri-green-900/50 p-2 rounded-lg">
                <div className="text-[9px] text-agri-green-300">லாபம் / நஷ்டம் (Booked P&L)</div>
                <div className={`text-base font-bold ${data.realized_summary.total_booked_profit_loss >= 0 ? 'text-emerald-300' : 'text-red-300'}`}>
                  {data.realized_summary.total_booked_profit_loss >= 0 ? '+' : ''}₹{Math.round(data.realized_summary.total_booked_profit_loss)?.toLocaleString()}
                </div>
                <div className="text-[9px] text-agri-cream-200/80">
                  வரம்பு (Margin): {data.realized_summary.overall_margin_pct !== null ? `${data.realized_summary.overall_margin_pct}%` : '—'}
                </div>
              </div>
              <div className="bg-agri-green-900/50 p-2 rounded-lg">
                <div className="text-[9px] text-agri-green-300">பணப்புழக்கம் (Cash Flow)</div>
                <div className={`text-base font-bold ${data.realized_summary.total_realized_cash_flow >= 0 ? 'text-emerald-300' : 'text-amber-300'}`}>
                  {data.realized_summary.total_realized_cash_flow >= 0 ? '+' : ''}₹{Math.round(data.realized_summary.total_realized_cash_flow)?.toLocaleString()}
                </div>
                <div className="text-[9px] text-agri-cream-200/80">
                  பெற்றது ₹{Math.round(data.realized_summary.total_realized_cash_received)?.toLocaleString()} • பாக்கி ₹{Math.round(data.realized_summary.total_outstanding_payments)?.toLocaleString()}
                </div>
              </div>
            </div>
          </div>

          {/* Contextual Chart 1: Crop-Wise Revenue vs Expenses Bar Chart */}
          {data.charts?.crop_comparison && data.charts.crop_comparison.length > 0 && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl p-2.5 space-y-2">
              <div className="flex items-center justify-between text-[10px] font-bold uppercase text-amber-200 tracking-wider">
                <span>📊 பயிர் வாரியான வருவாய் vs செலவு (Chart)</span>
                <span className="text-[9px] font-normal text-agri-green-300">🟢 Rev / 🟠 Exp</span>
              </div>
              <div className="space-y-2">
                {data.charts.crop_comparison.map((item, idx) => (
                  <div key={idx} className="space-y-0.5">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-semibold capitalize text-agri-cream-100">{item.crop}</span>
                      <span className={item.profit >= 0 ? 'text-emerald-300 font-bold' : 'text-red-300 font-bold'}>
                        {item.profit >= 0 ? '+' : ''}₹{Math.round(item.profit)?.toLocaleString()}
                      </span>
                    </div>
                    <div className="space-y-1">
                      <div className="flex items-center gap-1.5">
                        <div className="w-full h-2 bg-agri-green-950 rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 rounded-full transition-all" style={{ width: `${Math.max(2, item.rev_pct)}%` }} />
                        </div>
                        <span className="text-[9px] text-emerald-300 w-16 text-right shrink-0">₹{Math.round(item.revenue)?.toLocaleString()}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <div className="w-full h-2 bg-agri-green-950 rounded-full overflow-hidden">
                          <div className="h-full bg-amber-400 rounded-full transition-all" style={{ width: `${Math.max(2, item.exp_pct)}%` }} />
                        </div>
                        <span className="text-[9px] text-amber-300 w-16 text-right shrink-0">₹{Math.round(item.expenses)?.toLocaleString()}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Contextual Chart 2: Cash Flow & Outstanding Breakdown */}
          {data.charts?.cash_flow_breakdown && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl p-2.5 space-y-1.5">
              <div className="text-[10px] font-bold uppercase text-blue-300 tracking-wider">
                💧 பணப்புழக்கம் & நிலுவை (Cash Flow vs Receivables)
              </div>
              {(() => {
                const cf = data.charts.cash_flow_breakdown;
                const maxBar = Math.max(1, cf.realized_cash_received + cf.outstanding_receivable, cf.recorded_expenses);
                const recW = Math.round((cf.realized_cash_received / maxBar) * 100);
                const outW = Math.round((cf.outstanding_receivable / maxBar) * 100);
                const expW = Math.round((cf.recorded_expenses / maxBar) * 100);
                return (
                  <div className="space-y-1 text-[9px]">
                    <div className="flex justify-between text-agri-cream-200">
                      <span>வசூல் + பாக்கி (Inflow + Due)</span>
                      <span>₹{Math.round(cf.realized_cash_received + cf.outstanding_receivable)?.toLocaleString()}</span>
                    </div>
                    <div className="w-full h-2.5 bg-agri-green-950 rounded-full overflow-hidden flex">
                      <div className="h-full bg-emerald-400" style={{ width: `${recW}%` }} title="Realized Cash" />
                      <div className="h-full bg-red-400/80" style={{ width: `${outW}%` }} title="Outstanding Receivable" />
                    </div>
                    <div className="flex justify-between text-agri-cream-200 pt-0.5">
                      <span>பண்ணை செலவு (Farm Costs)</span>
                      <span>₹{Math.round(cf.recorded_expenses)?.toLocaleString()}</span>
                    </div>
                    <div className="w-full h-2 bg-agri-green-950 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-400" style={{ width: `${expW}%` }} />
                    </div>
                  </div>
                );
              })()}
            </div>
          )}

          {/* Crop-Wise P&L, Margin & Break-Even Table */}
          {data.crop_breakdown && data.crop_breakdown.length > 0 && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl overflow-hidden">
              <div className="px-2.5 py-1.5 bg-agri-green-950/60 border-b border-agri-green-700/40 text-[10px] font-bold uppercase text-agri-cream-100 tracking-wider">
                🧾 பயிர் வாரியான லாப-நஷ்ட & சமநிலை விலை அட்டவணை
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-agri-green-950/40 text-agri-green-300 border-b border-agri-green-800/60">
                      <th className="py-1.5 px-2">பயிர்</th>
                      <th className="py-1.5 px-2 text-right">செலவு</th>
                      <th className="py-1.5 px-2 text-right">வருவாய்</th>
                      <th className="py-1.5 px-2 text-right">P&L (வரம்பு)</th>
                      <th className="py-1.5 px-2 text-right">Break-Even</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/40">
                    {data.crop_breakdown.map((row, idx) => (
                      <tr key={idx} className="text-agri-cream-200">
                        <td className="py-1.5 px-2 font-semibold capitalize">
                          {row.crop}
                          {row.has_missing_costs && <span className="ml-1 text-amber-300" title="Missing recorded expenses">⚠️</span>}
                        </td>
                        <td className="py-1.5 px-2 text-right text-amber-200 whitespace-nowrap">₹{Math.round(row.expenses)?.toLocaleString()}</td>
                        <td className="py-1.5 px-2 text-right text-agri-cream-100 whitespace-nowrap">₹{Math.round(row.booked_revenue)?.toLocaleString()}</td>
                        <td className={`py-1.5 px-2 text-right font-bold whitespace-nowrap ${row.booked_profit >= 0 ? 'text-emerald-300' : 'text-red-300'}`}>
                          {row.booked_profit >= 0 ? '+' : ''}₹{Math.round(row.booked_profit)?.toLocaleString()}
                          {row.margin_pct !== null && <span className="block text-[8px] font-normal opacity-80">{row.margin_pct}%</span>}
                        </td>
                        <td className="py-1.5 px-2 text-right text-[9px] whitespace-nowrap">
                          {row.break_even_per_quintal !== null ? (
                            <>
                              <div className="text-blue-200 font-semibold">₹{Math.round(row.break_even_per_quintal)?.toLocaleString()}/qtl</div>
                              <div className="text-[8px] text-agri-green-300">₹{row.break_even_per_kg}/kg</div>
                            </>
                          ) : (
                            <span className="text-agri-green-300/60">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Separate Projection Block (Strictly Distinguished from Realized Income) */}
          {data.projection && (
            <div className="bg-indigo-950/40 border border-indigo-400/40 rounded-xl p-2.5 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase text-indigo-300 tracking-wider">
                  🔮 விற்பனை மதிப்பீடு (PROJECTION • NOT REALIZED)
                </span>
                <span className="text-[8px] px-1.5 py-0.5 rounded bg-indigo-900/80 text-indigo-200">
                  {data.projection.market_source_badge}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-[10px]">
                <div className="bg-indigo-950/50 p-1.5 rounded-lg">
                  <div className="text-[9px] text-indigo-200/70">சந்தை விலை ({data.projection.market_name})</div>
                  <div className="font-bold text-indigo-100">
                    ₹{Math.round(data.projection.market_modal_per_quintal)?.toLocaleString()}/qtl (₹{data.projection.market_modal_per_kg}/kg)
                  </div>
                </div>
                {data.projection.estimated_selling_proceeds > 0 ? (
                  <div className="bg-indigo-950/50 p-1.5 rounded-lg">
                    <div className="text-[9px] text-indigo-200/70">மதிப்பீட்டு வருமானம் ({data.projection.projected_quantity_display})</div>
                    <div className="font-bold text-emerald-300">
                      ~₹{Math.round(data.projection.estimated_selling_proceeds)?.toLocaleString()}
                    </div>
                  </div>
                ) : data.projection.projected_break_even_per_quintal !== null ? (
                  <div className="bg-indigo-950/50 p-1.5 rounded-lg">
                    <div className="text-[9px] text-indigo-200/70">சந்தை vs சமநிலை விலை</div>
                    <div className={`font-bold ${data.projection.market_spread_per_quintal >= 0 ? 'text-emerald-300' : 'text-red-300'}`}>
                      {data.projection.market_spread_per_quintal >= 0 ? '+' : ''}₹{Math.round(data.projection.market_spread_per_quintal)?.toLocaleString()}/qtl
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Sales Revenue Table & Payment Summary Card */}
      {type === 'revenue_ledger' && (
        <div className="space-y-2.5 text-xs">
          {data.action_note_ta && (
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl px-2.5 py-1.5 text-[11px] text-emerald-200">
              {data.action_note_ta}
            </div>
          )}

          {/* Active Filters */}
          {data.filters && Object.values(data.filters).some(Boolean) && (
            <div className="flex flex-wrap gap-1 text-[9px]">
              {data.filters.crop && <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-agri-green-200">🌾 {data.filters.crop}</span>}
              {data.filters.buyer && <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-amber-200">🤝 {data.filters.buyer}</span>}
              {data.filters.status && <span className="px-2 py-0.5 rounded-full bg-red-900/60 text-red-200">⏳ {data.filters.status}</span>}
              {data.filters.date_from && <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-agri-cream-200">📅 {data.filters.date_from}</span>}
            </div>
          )}

          {/* Payment Summary Boxes */}
          {data.payment_summary && (
            <div className="grid grid-cols-3 gap-2">
              <div className="bg-agri-green-900/60 border border-agri-green-700/40 p-2 rounded-xl text-center">
                <div className="text-[9px] uppercase text-agri-green-300">மொத்த வருவாய்</div>
                <div className="text-sm font-bold text-amber-200 mt-0.5">
                  ₹{Math.round(data.payment_summary.total_revenue || 0)?.toLocaleString()}
                </div>
                <div className="text-[9px] text-agri-green-300/80">{data.payment_summary.sale_count} விற்பனைகள்</div>
              </div>
              <div className="bg-agri-green-900/60 border border-emerald-700/40 p-2 rounded-xl text-center">
                <div className="text-[9px] uppercase text-emerald-300">பெற்ற தொகை</div>
                <div className="text-sm font-bold text-emerald-300 mt-0.5">
                  ₹{Math.round(data.payment_summary.total_received || 0)?.toLocaleString()}
                </div>
                <div className="text-[9px] text-emerald-200/80">{data.payment_summary.collection_rate_pct}% வசூல்</div>
              </div>
              <div className="bg-agri-green-900/60 border border-amber-700/40 p-2 rounded-xl text-center">
                <div className="text-[9px] uppercase text-red-300">நிலுவை பாக்கி</div>
                <div className="text-sm font-bold text-red-300 mt-0.5">
                  ₹{Math.round(data.payment_summary.total_outstanding || 0)?.toLocaleString()}
                </div>
                <div className="text-[9px] text-amber-200/80">
                  {(data.payment_summary.partial_count || 0) + (data.payment_summary.unpaid_count || 0)} நிலுவை
                </div>
              </div>
            </div>
          )}

          {/* Revenue Table */}
          {data.rows && data.rows.length > 0 ? (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl overflow-hidden">
              <div className="px-2.5 py-1.5 bg-agri-green-950/60 border-b border-agri-green-700/40 flex items-center justify-between text-[10px]">
                <span className="font-bold uppercase text-agri-cream-100 tracking-wider">
                  💵 விற்பனை வருவாய் அட்டவணை (Revenue Table)
                </span>
                <span className="text-agri-green-300">{data.rows.length} பதிவுகள்</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-agri-green-950/40 text-agri-green-300 border-b border-agri-green-800/60">
                      <th className="py-1.5 px-2">#</th>
                      <th className="py-1.5 px-2">தேதி / பயிர்</th>
                      <th className="py-1.5 px-2">வியாபாரி</th>
                      <th className="py-1.5 px-2 text-right">மொத்தம்</th>
                      <th className="py-1.5 px-2 text-right">பெற்றது / பாக்கி</th>
                      <th className="py-1.5 px-2 text-center">நிலை</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/40">
                    {data.rows.map((row) => {
                      const isHighlighted = data.highlight_ids && data.highlight_ids.includes(row.id);
                      return (
                        <tr
                          key={row.id}
                          className={isHighlighted ? 'bg-emerald-900/35 text-emerald-100' : 'text-agri-cream-200'}
                        >
                          <td className="py-1.5 px-2 font-mono text-[9px] text-agri-green-300">#{row.id}</td>
                          <td className="py-1.5 px-2">
                            <div className="font-semibold capitalize">{row.crop} ({row.quantity_display})</div>
                            <div className="text-[9px] text-agri-green-300/80">{row.sale_date} • ₹{row.unit_price}/unit</div>
                          </td>
                          <td className="py-1.5 px-2 text-[10px]">{row.buyer}</td>
                          <td className="py-1.5 px-2 text-right font-bold text-amber-200 whitespace-nowrap">
                            ₹{Number(row.total_amount)?.toLocaleString()}
                          </td>
                          <td className="py-1.5 px-2 text-right whitespace-nowrap">
                            <div className="text-emerald-300">₹{Number(row.received_amount)?.toLocaleString()}</div>
                            {row.outstanding_balance > 0 && (
                              <div className="text-[9px] text-red-300 font-semibold">பாக்கி ₹{Number(row.outstanding_balance)?.toLocaleString()}</div>
                            )}
                          </td>
                          <td className="py-1.5 px-2 text-center">
                            <span
                              className={`text-[8px] font-bold px-1.5 py-0.5 rounded uppercase ${
                                row.payment_status === 'paid'
                                  ? 'bg-emerald-500/20 text-emerald-300'
                                  : row.payment_status === 'partial'
                                  ? 'bg-amber-500/20 text-amber-300'
                                  : 'bg-red-500/20 text-red-300'
                              }`}
                            >
                              {row.payment_status}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="bg-agri-green-900/40 border border-agri-green-700/30 rounded-xl p-3 text-center text-[11px] text-agri-cream-200/80">
              விற்பனை பதிவுகள் எதுவும் இல்லை (No matching sales records)
            </div>
          )}
        </div>
      )}

      {/* Expense Ledger Table & Category Summary Card */}
      {type === 'expense_ledger' && (
        <div className="space-y-2.5 text-xs">
          {/* Action Status Banner */}
          {data.action_note_ta && (
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl px-2.5 py-1.5 text-[11px] text-emerald-200">
              {data.action_note_ta}
            </div>
          )}

          {/* Active Filters */}
          {data.filters && Object.values(data.filters).some(Boolean) && (
            <div className="flex flex-wrap gap-1 text-[9px]">
              {data.filters.crop && (
                <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-agri-green-200 border border-agri-green-600/40">
                  🌾 {data.filters.crop}
                </span>
              )}
              {data.filters.category && (
                <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-amber-200 border border-agri-green-600/40">
                  🏷️ {data.filters.category}
                </span>
              )}
              {data.filters.item_query && (
                <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-blue-200 border border-agri-green-600/40">
                  🔍 {data.filters.item_query}
                </span>
              )}
              {data.filters.date_from && (
                <span className="px-2 py-0.5 rounded-full bg-agri-green-800/80 text-agri-cream-200 border border-agri-green-600/40">
                  📅 {data.filters.date_from}
                </span>
              )}
            </div>
          )}

          {/* Category Summaries */}
          {data.category_summary && data.category_summary.length > 0 && (
            <div className="bg-agri-green-900/50 border border-agri-green-700/40 rounded-xl p-2.5 space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-bold uppercase text-emerald-300 tracking-wider">
                <span>📊 பிரிவு வாரியான செலவு (Category Summary)</span>
                <span className="text-amber-200">மொத்தம் ₹{Number(data.total_amount)?.toLocaleString()}</span>
              </div>
              <div className="space-y-1">
                {data.category_summary.map((cat, idx) => (
                  <div key={idx} className="space-y-0.5">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="text-agri-cream-100 capitalize font-medium">
                        {cat.category} <span className="text-agri-green-300/80">({cat.count})</span>
                      </span>
                      <span className="text-amber-200 font-semibold">
                        ₹{Number(cat.total)?.toLocaleString()} <span className="text-[9px] text-agri-green-300">({cat.percentage}%)</span>
                      </span>
                    </div>
                    <div className="w-full h-1.5 bg-agri-green-950 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-emerald-400/80 rounded-full"
                        style={{ width: `${Math.min(100, Math.max(4, cat.percentage))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Expense Table */}
          {data.rows && data.rows.length > 0 ? (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl overflow-hidden">
              <div className="px-2.5 py-1.5 bg-agri-green-950/60 border-b border-agri-green-700/40 flex items-center justify-between text-[10px]">
                <span className="font-bold uppercase text-agri-cream-100 tracking-wider">
                  🧾 செலவு அட்டவணை (Expense Table)
                </span>
                <span className="text-agri-green-300">{data.record_count} பதிவுகள்</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-agri-green-950/40 text-agri-green-300 border-b border-agri-green-800/60">
                      <th className="py-1.5 px-2">#</th>
                      <th className="py-1.5 px-2">தேதி</th>
                      <th className="py-1.5 px-2">பொருள் / பிரிவு</th>
                      <th className="py-1.5 px-2">பயிர்</th>
                      <th className="py-1.5 px-2 text-right">தொகை</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-agri-green-800/40">
                    {data.rows.map((row) => {
                      const isHighlighted = data.highlight_ids && data.highlight_ids.includes(row.id);
                      return (
                        <tr
                          key={row.id}
                          className={isHighlighted ? 'bg-emerald-900/35 text-emerald-100' : 'text-agri-cream-200'}
                        >
                          <td className="py-1.5 px-2 font-mono text-[9px] text-agri-green-300">#{row.id}</td>
                          <td className="py-1.5 px-2 text-[9px] whitespace-nowrap">{row.transaction_date}</td>
                          <td className="py-1.5 px-2">
                            <div className="font-semibold">{row.item}</div>
                            <div className="text-[9px] text-agri-green-300/80 uppercase">{row.category}</div>
                          </td>
                          <td className="py-1.5 px-2 text-[9px]">{row.crop || '—'}</td>
                          <td className="py-1.5 px-2 text-right font-bold text-amber-200 whitespace-nowrap">
                            ₹{Number(row.amount)?.toLocaleString()}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="bg-agri-green-900/40 border border-agri-green-700/30 rounded-xl p-3 text-center text-[11px] text-agri-cream-200/80">
              செலவு பதிவுகள் எதுவும் இல்லை (No matching expenses)
            </div>
          )}
        </div>
      )}

      {/* Financial Summary Card */}
      {type === 'financial_summary' && (
        <div className="space-y-2 text-xs">
          <div className="grid grid-cols-3 gap-2">
            <div className="bg-agri-green-900/60 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-emerald-300">விற்பனை</div>
              <div className="text-sm font-bold text-agri-cream-100">₹{Math.round(data.total_sales)?.toLocaleString()}</div>
            </div>
            <div className="bg-agri-green-900/60 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-amber-300">செலவு</div>
              <div className="text-sm font-bold text-agri-cream-100">₹{Math.round(data.total_expenses)?.toLocaleString()}</div>
            </div>
            <div className="bg-agri-green-900/60 p-2 rounded-xl text-center">
              <div className="text-[10px] uppercase text-blue-300">நிகர லாபம்</div>
              <div className="text-sm font-bold text-emerald-300">₹{Math.round(data.net_profit)?.toLocaleString()}</div>
            </div>
          </div>
          {data.category_summary && data.category_summary.length > 0 && (
            <div className="bg-agri-green-900/40 border border-agri-green-700/40 rounded-xl p-2 space-y-1">
              <div className="text-[9px] uppercase font-bold text-agri-green-300">பிரிவு வாரியான செலவு:</div>
              <div className="flex flex-wrap gap-1.5">
                {data.category_summary.map((cat, idx) => (
                  <span key={idx} className="text-[10px] px-2 py-0.5 rounded-lg bg-agri-green-950/60 border border-agri-green-700/40 text-amber-200">
                    {cat.category}: ₹{Number(cat.total)?.toLocaleString()} ({cat.percentage}%)
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Clarification Needed Card */}
      {type === 'clarification' && (
        <div className="bg-amber-500/10 border border-amber-500/30 p-2.5 rounded-xl text-xs space-y-1">
          <div className="text-[10px] font-bold text-amber-300 uppercase tracking-wider">
            கூடுதல் தகவல் தேவை (Missing Parameter)
          </div>
          <p className="text-[11px] text-agri-cream-100 leading-snug">
            {data.prompt}
          </p>
        </div>
      )}

      {/* Cancelled Card */}
      {type === 'cancelled' && (
        <div className="bg-red-500/10 border border-red-500/30 p-2.5 rounded-xl text-xs">
          <div className="text-[11px] text-red-300 font-semibold">
            {data.message}
          </div>
        </div>
      )}

      {/* Verified RAG Advisory Catalog (voice navigation) */}
      {type === 'advisory_catalog' && data.topics && (
        <div className="space-y-3 text-sm">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {data.topics.map((t, i) => (
              <div key={i} className="bg-agri-green-950/70 border border-agri-green-700/50 p-3 rounded-xl">
                <div className="font-bold text-agri-cream-50">{t.condition_name_ta || t.condition_name}</div>
                <div className="text-xs text-emerald-300 mt-0.5">
                  🌾 {t.crop_ta || t.crop} • {t.source_name}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Help / Capabilities Card */}
      {type === 'help' && data.capabilities && (
        <div className="space-y-1.5 text-xs">
          <div className="grid grid-cols-1 gap-1.5">
            {data.capabilities.map((cap, i) => (
              <div key={i} className="bg-agri-green-900/50 border border-agri-green-700/30 p-2 rounded-lg flex items-center justify-between">
                <span className="font-semibold text-agri-cream-100 text-[11px]">{cap.title}</span>
                <span className="text-[10px] text-agri-green-300 italic truncate ml-2">"{cap.example}"</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
