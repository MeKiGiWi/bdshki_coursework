import React, { useEffect, useState } from 'react';
import ReactDOM from 'react-dom/client';
import './style.css';
import { api, type Category, type EquipmentType, type User } from './api';

type Rental = { id: number; client_id: number; client_name?: string; status: string; start_at: string; end_at: string; pricing_mode: string; total_amount: string; deposit_amount: string; rental_balance?: string; deposit_balance?: string; positions?: Position[]; assignments?: Assignment[]; financial_entries?: Ledger[] };
type Position = { id: number; equipment_type_id: number | null; kit_id: number | null; kit_name: string | null; quantity: number };
type Assignment = { id: number; equipment_item_id: number; inventory_number: string; assigned_to: string | null };
type Ledger = { id: number; balance_type: string; entry_type: string; amount: string };
type Kit = { id: number; name: string; discount_percent: string; items: { name: string; quantity: number }[] };
type Promo = { id: number; code: string; description: string };
const money = (value?: string | number) => `${Number(value ?? 0).toLocaleString('ru-RU')} ₽`;
function localDateTime(value: Date) {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function paidAmount(entries: Ledger[] = []) {
  const cents = entries.reduce((sum, entry) => {
    if (entry.balance_type !== 'rental' || !['payment', 'payment_refund'].includes(entry.entry_type)) return sum;
    return sum - Math.round(Number(entry.amount) * 100);
  }, 0);
  return cents / 100;
}

const date = (value: string) => new Date(value).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
const statuses: Record<string, string> = { created: 'Черновик', confirmed: 'Подтверждена', active: 'Активна', completed: 'Завершена', cancelled: 'Отменена', expired: 'Истекла' };

function Reports() {
  const [rows, setRows] = useState<Record<string, string | number>[]>([]);
  const [report, setReport] = useState('financial');
  const [reportError, setReportError] = useState('');
  const [refreshError, setRefreshError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let current = true;
    setRows([]);
    setReportError('');
    void api<Record<string, string | number>[]>(`/api/reports/${report}`)
      .then(data => { if (current) setRows(data); })
      .catch(error => { if (current) setReportError(error.message); });
    return () => { current = false; };
  }, [report, revision]);

  async function refreshRevenue() {
    setRefreshing(true);
    setRefreshError('');
    try {
      await api('/api/reports/refresh-materialized', { method: 'POST' });
      setRevision(value => value + 1);
    } catch (error) {
      setRefreshError(error instanceof Error ? error.message : 'Не удалось обновить выручку.');
    } finally {
      setRefreshing(false);
    }
  }
  return <>
    <div className="title">
      <div><p className="eyebrow">АНАЛИТИКА</p><h1>Отчёты проката</h1></div>
      <div className="actions">
        {report === 'revenue-dynamics' && (
          <button className="secondary" disabled={refreshing} onClick={() => void refreshRevenue()}>
            {refreshing ? 'Обновление…' : 'Обновить'}
          </button>
        )}
        <select value={report} disabled={refreshing} onChange={event => {
          setRefreshError('');
          setReport(event.target.value);
        }}>
          <option value="financial">NS и GP</option>
          <option value="revenue-dynamics">Динамика выручки</option>
          <option value="revenue-ranking">Рейтинг инвентаря</option>
          <option value="active-rentals">Активные аренды</option>
          <option value="utilization">Загрузка</option>
          <option value="client-liabilities">Задолженности</option>
          <option value="maintenance">Обслуживание</option>
          <option value="promotions">Промокоды</option>
          <option value="kits">Комплекты</option>
        </select>
      </div>
    </div>
    {reportError && <p className="error" role="alert">{reportError}</p>}
    {refreshError && <p className="error" role="alert">{refreshError}</p>}
    <section className="card table-card">
      <table>
        <thead><tr>{rows[0] && Object.keys(rows[0]).map(key => <th key={key}>{key}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => (
          <tr key={index}>{Object.values(row).map((value, i) => <td key={i}>{String(value ?? '—')}</td>)}</tr>
        ))}</tbody>
      </table>
      {!rows.length && !reportError && <p>Нет данных для отчёта.</p>}
    </section>
  </>;
}

type Application = { id: number; full_name: string; email: string; created_at: string; approval_status: string };
function Applications() {
  const [items, setItems] = useState<Application[]>([]);
  const [filter, setFilter] = useState('pending');
  const load = async () => setItems(await api<Application[]>(`/api/admin/employee-applications?status=${filter}`));
  useEffect(() => { void load(); }, [filter]);
  const decide = async (id: number, status: string) => { await api(`/api/admin/employee-applications/${id}`, { method: 'POST', body: JSON.stringify({ status }) }); await load(); };
  return <><div className="title"><div><p className="eyebrow">АДМИНИСТРИРОВАНИЕ</p><h1>Заявки сотрудников</h1></div><select value={filter} onChange={e => setFilter(e.target.value)}><option value="pending">Ожидают</option><option value="approved">Подтверждены</option><option value="rejected">Отклонены</option></select></div><section className="card table-card"><table><thead><tr><th>Сотрудник</th><th>Email</th><th>Дата</th><th>Статус</th><th>Действия</th></tr></thead><tbody>{items.map(x => <tr key={x.id}><td>{x.full_name}</td><td>{x.email}</td><td>{date(x.created_at)}</td><td>{x.approval_status}</td><td className="actions"><button onClick={() => void decide(x.id, 'approved')}>Подтвердить</button><button className="secondary" onClick={() => void decide(x.id, 'rejected')}>Отклонить</button></td></tr>)}</tbody></table>{!items.length && <p>Заявок с таким статусом нет.</p>}</section></>;
}

function App() {
  const [session, setSession] = useState(0);
  const logout = () => {
    localStorage.removeItem('token');
    setSession(previous => previous + 1);
  };
  return <RentalSession key={session} onLogout={logout} />;
}

function RentalSession({ onLogout }: { onLogout: () => void }) {
  const [user, setUser] = useState<User | null>(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [registering, setRegistering] = useState(false);
  const [fullName, setFullName] = useState('');
  const [requestedRole, setRequestedRole] = useState('client');
  const [types, setTypes] = useState<EquipmentType[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [kits, setKits] = useState<Kit[]>([]);
  const [promos, setPromos] = useState<Promo[]>([]);
  const [rentals, setRentals] = useState<Rental[]>([]);
  const [selected, setSelected] = useState<Rental | null>(null);
  const [typeId, setTypeId] = useState('1');
  const [kitId, setKitId] = useState('');
  const [promoId, setPromoId] = useState('');
  const [mode, setMode] = useState('hourly');
  const [start, setStart] = useState(localDateTime(new Date(Date.now() + 86400000)));
  const [duration, setDuration] = useState('3');
  const [available, setAvailable] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [tab, setTab] = useState<'catalog' | 'rentals' | 'reports' | 'admin'>('catalog');

  const run = async (operation: () => Promise<void>) => { setError(''); setNotice(''); try { await operation(); } catch (reason) { setError((reason as Error).message); } };
  const load = () => run(async () => {
    const [typeResult, categoryResult, rentalResult] = await Promise.all([
      api<{ items: EquipmentType[] }>('/api/equipment-types?limit=100'), api<Category[]>('/api/categories'), api<{ items: Rental[] }>('/api/rentals?limit=100'),
    ]);
    setTypes(typeResult.items); setCategories(categoryResult); setRentals(rentalResult.items);
    if (typeResult.items[0]) setTypeId(String(typeResult.items[0].id));
    if (user?.role === 'client') {
      setKits(await api<Kit[]>('/api/kits')); setPromos(await api<Promo[]>('/api/promo-codes'));
    }
  });
  useEffect(() => { if (user) void load(); }, [user]);
  const login = (event: React.FormEvent) => {
    event.preventDefault(); void run(async () => {
      const result = await api<{ access_token?: string; user: User; message?: string }>(registering ? '/api/auth/register' : '/api/auth/login', { method: 'POST', body: JSON.stringify(registering ? { email, password, full_name: fullName, requested_role: requestedRole } : { email, password }) });
      if (result.access_token) { localStorage.setItem('token', result.access_token); setUser(result.user); }
      else setError(result.message ?? 'Заявка отправлена');
    });
  };
  const check = () => run(async () => {
    const startAt = new Date(start); const endAt = new Date(startAt.getTime() + Number(duration) * (mode === 'daily' ? 24 : 1) * 3600000);
    const params = new URLSearchParams({ equipment_type_id: typeId, start_at: startAt.toISOString(), end_at: endAt.toISOString() });
    setAvailable((await api<{ available: number }>(`/api/availability?${params}`)).available);
  });
  const create = () => run(async () => {
    const startAt = new Date(start); const endAt = new Date(startAt.getTime() + Number(duration) * (mode === 'daily' ? 24 : 1) * 3600000);
    const position = kitId ? { kit_id: Number(kitId), quantity: 1 } : { equipment_type_id: Number(typeId), quantity: 1 };
    const rental = await api<Rental>('/api/rentals', { method: 'POST', body: JSON.stringify({ start_at: startAt.toISOString(), end_at: endAt.toISOString(), pricing_mode: mode, positions: [position], promo_code_id: promoId ? Number(promoId) : null }) });
    await load(); setNotice(`Черновик №${rental.id}: ${money(rental.total_amount)}, залог ${money(rental.deposit_amount)}`);
  });
  const action = (id: number, name: string, body?: unknown) => run(async () => {
    const rental = await api<Rental>(`/api/rentals/${id}/${name}`, { method: 'POST', body: JSON.stringify(body ?? {}) });
    setSelected(rental); await load(); setNotice(`Аренда №${id}: ${statuses[rental.status]}`);
  });
  const open = (rental: Rental) => run(async () => setSelected(await api<Rental>(`/api/rentals/${rental.id}`)));
  const extend = (rental: Rental) => {
    const newEnd = new Date(new Date(rental.end_at).getTime() + 3600000);
    if (confirm(`Продлить аренду до ${date(newEnd.toISOString())}?`)) {
      void action(rental.id, 'extend', { new_end_at: newEnd.toISOString() });
    }
  };
  const returnRental = (rental: Rental) => { const active = rental.assignments?.filter(x => !x.assigned_to) ?? []; if (confirm('Вернуть все единицы без повреждений?')) void action(rental.id, 'return', { inspections: active.map(x => ({ assignment_id: x.id, outcome: 'ok' })) }); };
  const replace = (rental: Rental) => { const active = rental.assignments?.find(x => !x.assigned_to); if (!active) return; const newId = prompt('ID новой единицы того же типа'); if (newId) void action(rental.id, 'replace-equipment', { assignment_id: active.id, new_equipment_item_id: Number(newId), outcome: 'damaged', comment: 'Повреждение при эксплуатации', damage_amount: 500, reason: 'Замена после повреждения' }); };

  if (!user) return <main className="login"><section className="card"><p className="eyebrow">SPORT RENTAL</p><h1>Прокат спортивного инвентаря</h1><div className="auth-tabs"><button className={!registering ? 'active' : 'secondary'} onClick={() => setRegistering(false)}>Вход</button><button className={registering ? 'active' : 'secondary'} onClick={() => setRegistering(true)}>Регистрация</button></div><form onSubmit={login}>{registering && <><label>Имя<input required minLength={2} value={fullName} onChange={e => setFullName(e.target.value)} /></label><label>Роль<select value={requestedRole} onChange={e => setRequestedRole(e.target.value)}><option value="client">Клиент</option><option value="employee">Сотрудник</option></select></label></>}<label>Email<input type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label><label>Пароль<input type="password" required minLength={8} value={password} onChange={e => setPassword(e.target.value)} /></label>{registering && requestedRole === 'employee' && <small>Заявка сотрудника отправляется на подтверждение администратору.</small>}{error && <p className="error">{error}</p>}<button>{registering ? 'Зарегистрироваться' : 'Войти'}</button></form><div className="demo"><b>Демо-доступ</b><span>Клиент: client@demo.ru / client123</span><span>Сотрудник: employee@demo.ru / employee123</span><span>Админ: admin@demo.ru / admin123</span></div></section></main>;

  const staff = user.role !== 'client';
  const validDuration = Number.isInteger(Number(duration)) && Number(duration) > 0;
  return <><header><b>SPORT RENTAL</b><nav><button className="link" onClick={() => setTab('catalog')}>Каталог</button><button className="link" onClick={() => setTab('rentals')}>{staff ? 'Операции' : 'Мои аренды'}</button>{staff && <button className="link" onClick={() => setTab('reports')}>Отчёты</button>}{user.role === 'admin' && <button className="link" onClick={() => setTab('admin')}>Заявки</button>}</nav><span>{user.full_name} · {user.role === 'admin' ? 'Администратор' : staff ? 'Сотрудник' : 'Клиент'}</span><button className="secondary" onClick={onLogout}>Выйти</button></header><main>
    {error && <p className="alert error">{error}</p>}{notice && <p className="alert success">{notice}</p>}
    {tab === 'catalog' && <><div className="title"><div><p className="eyebrow">КАТАЛОГ</p><h1>Выберите инвентарь</h1></div><a href="/api/docs" target="_blank">Swagger API</a></div><section className="grid">{types.map(x => <article className="card" key={x.id}><span className="tag">{categories.find(c => c.id === x.category_id)?.name}</span><h2>{x.name}</h2><p>{x.description}</p><div className="prices"><span><b>{x.hourly_rate} ₽</b> / час</span><span><b>{x.daily_rate} ₽</b> / сутки</span></div><small>Залог: {x.deposit} ₽</small></article>)}</section>
      {user.role === 'client' && <section className="card booking"><p className="eyebrow">НОВАЯ АРЕНДА</p><h2>Рассчитать стоимость</h2><div className="form-grid"><label>Начало<input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} /></label><label>{mode === 'daily' ? 'Длительность, суток' : 'Длительность, часов'}<input type="number" min="1" required value={duration} onChange={e => setDuration(e.target.value)} /></label><label>Тариф<select value={mode} onChange={e => setMode(e.target.value)}><option value="hourly">Почасовой</option><option value="daily">Суточный</option></select></label><label>Инвентарь<select value={typeId} disabled={!!kitId} onChange={e => setTypeId(e.target.value)}>{types.map(x => <option value={x.id} key={x.id}>{x.name}</option>)}</select></label><label>Комплект<select value={kitId} onChange={e => setKitId(e.target.value)}><option value="">Без комплекта</option>{kits.map(x => <option value={x.id} key={x.id}>{x.name} (−{x.discount_percent}%)</option>)}</select></label><label>Промокод<select value={promoId} onChange={e => setPromoId(e.target.value)}><option value="">Без промокода</option>{promos.map(x => <option value={x.id} key={x.id}>{x.code} — {x.description}</option>)}</select></label></div><div className="kit-grid">{kits.map(kit => <button type="button" className={`kit-card ${kitId === String(kit.id) ? 'selected' : ''}`} key={kit.id} onClick={() => setKitId(kitId === String(kit.id) ? '' : String(kit.id))}><b>{kit.name}</b><span>Скидка {kit.discount_percent}%</span><small>{kit.items.map(item => item.name).join(' · ')}</small></button>)}</div>{kitId && <button type="button" className="link-reset" onClick={() => setKitId('')}>Сбросить комплект</button>}<div className="actions"><button className="secondary" disabled={!validDuration} onClick={() => void check()}>Проверить наличие</button><button disabled={!validDuration} onClick={() => void create()}>Создать черновик</button>{available !== null && <b>Доступно: {available}</b>}</div></section>}
    </>}
    {tab === 'rentals' && <><div className="title"><div><p className="eyebrow">АРЕНДЫ</p><h1>{staff ? 'Операции проката' : 'Мои аренды'}</h1></div><button className="secondary" onClick={() => void load()}>Обновить</button></div><div className="rental-layout"><section className="card table-card"><table><thead><tr><th>№</th><th>Период</th><th>Статус</th><th>Сумма</th><th></th></tr></thead><tbody>{rentals.map(x => <tr key={x.id}><td>{x.id}</td><td>{date(x.start_at)} — {date(x.end_at)}</td><td><span className={`status ${x.status}`}>{statuses[x.status]}</span></td><td>{money(x.total_amount)}</td><td><button className="secondary" onClick={() => void open(x)}>Открыть</button></td></tr>)}</tbody></table></section>
      {selected && <section className="card detail"><div className="title"><h2>Аренда №{selected.id}</h2><span className={`status ${selected.status}`}>{statuses[selected.status]}</span></div><p>{date(selected.start_at)} — {date(selected.end_at)}</p><p><b>Стоимость:</b> {money(selected.total_amount)} · <b>Залог:</b> {money(selected.deposit_amount)}</p><p><b>Всего оплачено:</b> {money(paidAmount(selected.financial_entries))} · <b>Долг:</b> {money(selected.rental_balance)}</p><p><b>Заблокировано:</b> {money(selected.deposit_balance)}</p><h3>Состав</h3><ul>{selected.positions?.map(x => <li key={x.id}>{x.kit_name ?? types.find(t => t.id === x.equipment_type_id)?.name} × {x.quantity}</li>)}</ul>{!!selected.assignments?.length && <><h3>Выданные единицы</h3><ul>{selected.assignments.map(x => <li key={x.id}>{x.inventory_number} {x.assigned_to ? '· возвращена/заменена' : '· активна'}</li>)}</ul></>}<div className="actions">{selected.status === 'created' && user.role === 'client' && <><button onClick={() => void action(selected.id, 'confirm')}>Оплатить и подтвердить</button><button className="secondary" onClick={() => void action(selected.id, 'cancel')}>Отменить</button></>}{selected.status === 'confirmed' && user.role === 'client' && <button className="secondary" onClick={() => void action(selected.id, 'cancel')}>Отменить</button>}{selected.status === 'confirmed' && staff && <button onClick={() => void action(selected.id, 'issue')}>Выдать инвентарь</button>}{selected.status === 'active' && user.role === 'client' && <button onClick={() => extend(selected)}>Продлить на час</button>}{selected.status === 'active' && staff && <><button className="secondary" onClick={() => replace(selected)}>Заменить повреждённую</button><button onClick={() => returnRental(selected)}>Принять возврат</button></>}</div>{!!selected.financial_entries?.length && <><h3>Финансовые операции</h3><div className="ledger">{selected.financial_entries.map(x => <div key={x.id}><span>{x.entry_type}</span><b>{money(x.amount)}</b></div>)}</div></>}</section>}</div></>}
    {tab === 'reports' && staff && <Reports />}
    {tab === 'admin' && user.role === 'admin' && <Applications />}
  </main></>;
}
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
