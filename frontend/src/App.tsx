import { useEffect, useState } from 'react';
import WebApp from '@twa-dev/sdk';
import axios from 'axios';
import { Shield, Forward, Settings, RefreshCw, Plus, Trash2, Power, FileArchive } from 'lucide-react';

interface BackupJob {
  id?: number;
  name: string;
  local_path: string;
  channel_id: string;
  password: string;
  is_active: boolean;
  total_size_bytes?: number;
  last_successful_backup?: string;
}

interface Status {
  forwarder: { current: number; total: number; status: string };
  backup: { 
    current_file: string; 
    status: string; 
    current_task: string;
    task_progress: number; // 0-100
    active_job_id?: number;
  };
  is_connected: boolean;
}

const formatBytes = (bytes: number) => {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
};

const formatDate = (dateStr?: string) => {
  if (!dateStr) return 'Never';
  const date = new Date(dateStr);
  return date.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
};

function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [jobs, setJobs] = useState<BackupJob[]>([]);
  const [activeTab, setActiveTab] = useState<'forwarder' | 'backup' | 'settings'>('forwarder');
  const [showAddJob, setShowAddJob] = useState(false);
  const [newJob, setNewJob] = useState<BackupJob>({
    name: '', local_path: '', channel_id: '', password: '', is_active: true
  });
  const [isAdding, setIsAdding] = useState(false);

  useEffect(() => {
    WebApp.ready();
    WebApp.expand();
    
    fetchStatus();
    fetchJobs();

    const interval = setInterval(fetchStatus, 1500);
    return () => clearInterval(interval);
  }, []);

  const fetchStatus = async () => {
    try {
      const res = await axios.get('/api/status');
      setStatus(res.data);
    } catch (e) { console.error(e); }
  };

  const fetchJobs = async () => {
    try {
      const res = await axios.get('/api/backup/jobs');
      setJobs(res.data);
    } catch (e) { console.error(e); }
  };

  const addJob = async () => {
    if (!newJob.name || !newJob.local_path || !newJob.channel_id || !newJob.password) {
      WebApp.showAlert("Please fill in all fields");
      return;
    }
    
    setIsAdding(true);
    try {
      await axios.post('/api/backup/jobs', newJob);
      setNewJob({ name: '', local_path: '', channel_id: '', password: '', is_active: true });
      setShowAddJob(false);
      await fetchJobs();
      WebApp.HapticFeedback.notificationOccurred('success');
    } catch (e: any) { 
      console.error("Add job failed:", e);
      WebApp.showAlert(`Failed to add channel: ${e.response?.data?.detail || e.message}`);
      WebApp.HapticFeedback.notificationOccurred('error');
    } finally {
      setIsAdding(false);
    }
  };

  const deleteJob = async (id: number) => {
    if (window.confirm("Delete this backup job?")) {
      await axios.delete(`/api/backup/jobs/${id}`);
      fetchJobs();
    }
  };

  const toggleJob = async (id: number) => {
    try {
      WebApp.HapticFeedback.impactOccurred('light');
      // Optimistic update
      setJobs(prev => prev.map(j => j.id === id ? { ...j, is_active: !j.is_active } : j));
      
      await axios.post(`/api/backup/jobs/${id}/toggle`);
      await fetchJobs();
    } catch (e) {
      console.error("Toggle failed", e);
      await fetchJobs();
      WebApp.showAlert("Failed to toggle backup status.");
    }
  };

  return (
    <div className="min-h-screen bg-[var(--tg-theme-bg-color)] text-[var(--tg-theme-text-color)] font-sans p-4 pb-24">
      <header className="flex justify-between items-center mb-6">
        <h1 className="text-xl font-bold">Forwarder Cloud</h1>
        <div className={`h-3 w-3 rounded-full ${status?.is_connected ? 'bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.6)]' : 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.6)]'}`}></div>
      </header>

      {/* Tabs */}
      <div className="flex bg-[var(--tg-theme-secondary-bg-color)] p-1 rounded-xl mb-6 sticky top-0 z-10 shadow-sm border border-[var(--tg-theme-hint-color)] opacity-90">
        <button onClick={() => setActiveTab('forwarder')} className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'forwarder' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}><Forward size={20} /><span className="text-[10px] mt-1">Forwarder</span></button>
        <button onClick={() => setActiveTab('backup')} className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'backup' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}><Shield size={20} /><span className="text-[10px] mt-1">Cloud</span></button>
        <button onClick={() => setActiveTab('settings')} className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'settings' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}><Settings size={20} /><span className="text-[10px] mt-1">Settings</span></button>
      </div>

      <main>
        {activeTab === 'forwarder' && (
          <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl shadow-sm">
            <h2 className="font-semibold mb-4 flex items-center gap-2"><Forward size={18} className="text-blue-500" /> Channel Forwarder</h2>
            <div className="space-y-3">
              <div className="flex justify-between text-sm opacity-70"><span>Status</span><span className="capitalize font-medium text-blue-500">{status?.forwarder.status || 'Idle'}</span></div>
              {status?.forwarder.status === 'running' && (
                <div className="space-y-1">
                  <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden"><div className="bg-blue-500 h-full transition-all duration-500" style={{ width: `${(status.forwarder.current / status.forwarder.total) * 100}%` }}></div></div>
                  <p className="text-[10px] text-right opacity-50">{status.forwarder.current} / {status.forwarder.total}</p>
                </div>
              )}
              <div className="flex gap-2 pt-2">
                <button onClick={() => axios.post('/api/forwarder/start')} disabled={status?.forwarder.status === 'running'} className="flex-1 bg-blue-500 text-white py-3 rounded-xl font-medium disabled:opacity-50">Start</button>
                <button onClick={() => axios.post('/api/forwarder/stop')} className="flex-1 bg-red-500 text-white py-3 rounded-xl font-medium">Stop</button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'backup' && (
          <div className="space-y-4">
            <div className="flex justify-between items-center mb-2">
              <h2 className="font-semibold flex items-center gap-2"><Shield size={18} className="text-green-500" /> Backup Channels</h2>
              <button onClick={() => setShowAddJob(!showAddJob)} className="bg-blue-500 text-white p-2 rounded-full shadow-lg"><Plus size={20} /></button>
            </div>

            {showAddJob && (
              <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl space-y-3 animate-in fade-in zoom-in duration-200 shadow-lg">
                <input type="text" placeholder="Name (e.g., Mac Backup)" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.name} onChange={e => setNewJob({...newJob, name: e.target.value})} />
                <input type="text" placeholder="Local Path" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.local_path} onChange={e => setNewJob({...newJob, local_path: e.target.value})} />
                <input type="text" placeholder="Channel ID / URL" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.channel_id} onChange={e => setNewJob({...newJob, channel_id: e.target.value})} />
                <input type="password" placeholder="Encryption Password" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.password} onChange={e => setNewJob({...newJob, password: e.target.value})} />
                <button 
                  onClick={addJob} 
                  disabled={isAdding}
                  className="w-full bg-blue-500 text-white py-3 rounded-xl font-bold disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {isAdding ? <><RefreshCw size={18} className="animate-spin" /> Adding...</> : 'Add Channel'}
                </button>
              </div>
            )}

            <div className="space-y-4">
              {jobs.map(job => (
                <div key={job.id} className={`bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl relative overflow-hidden border-2 transition-all duration-300 ${job.is_active ? 'border-blue-500/40 shadow-md' : 'border-transparent opacity-80'}`}>
                  <div className="flex justify-between items-start mb-3">
                    <div className="flex-1">
                      <h3 className="font-bold flex items-center gap-2 truncate max-w-[180px]">
                        {job.name}
                        {job.is_active && <span className="flex h-2 w-2 rounded-full bg-green-500 animate-pulse"></span>}
                      </h3>
                      <div className="flex flex-col gap-0.5 mt-1">
                        <p className="text-[10px] opacity-60 truncate max-w-[220px]">{job.local_path}</p>
                        <div className="flex items-center gap-2 text-[9px] font-medium">
                          <span className="text-blue-500 uppercase tracking-tighter">Size: {formatBytes(job.total_size_bytes || 0)}</span>
                          <span className="opacity-40">|</span>
                          <span className="text-gray-500 uppercase tracking-tighter">Last Update: {formatDate(job.last_successful_backup)}</span>
                        </div>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button 
                        onClick={() => toggleJob(job.id!)} 
                        className={`p-2.5 rounded-xl transition-all duration-300 ${job.is_active ? 'bg-green-500 text-white shadow-md shadow-green-500/20' : 'bg-gray-300 text-gray-500'}`}
                      >
                        <Power size={18} />
                      </button>
                      <button onClick={() => deleteJob(job.id!)} className="p-2.5 text-red-500 rounded-xl hover:bg-red-500/10 transition-colors">
                        <Trash2 size={18} />
                      </button>
                    </div>
                  </div>

                  {/* Individual Job Progress */}
                  {job.is_active && status && status.backup.active_job_id === job.id && status.backup.status !== 'idle' && (
                    <div className="mt-4 p-3 bg-[var(--tg-theme-bg-color)] rounded-xl border border-blue-500/20 animate-in slide-in-from-bottom-2 duration-300">
                      <div className="flex justify-between text-[10px] mb-2 items-center">
                        <span className="flex items-center gap-1.5 font-semibold text-blue-500">
                          {status.backup.current_task === 'Compressing' && <FileArchive size={12} className="animate-bounce" />}
                          {status.backup.current_task === 'Uploading' && <Forward size={12} className="animate-pulse" />}
                          {status.backup.current_task}
                        </span>
                        <span className="opacity-60 text-[9px] truncate max-w-[120px]">{status.backup.current_file}</span>
                      </div>
                      <div className="w-full bg-gray-200 rounded-full h-1.5 overflow-hidden">
                        <div 
                          className={`h-full transition-all duration-500 ${status.backup.status === 'Error' ? 'bg-red-500' : 'bg-blue-500'}`}
                          style={{ width: `${status.backup.task_progress}%` }}
                        ></div>
                      </div>
                      <div className="flex justify-between mt-1.5">
                         <span className="text-[9px] font-bold text-blue-600">{status.backup.task_progress}%</span>
                         <span className="text-[9px] opacity-40 italic">{status.backup.status}</span>
                      </div>
                    </div>
                  )}

                  {!job.is_active && (
                    <div className="mt-2 text-[9px] uppercase tracking-widest font-black text-gray-400 flex items-center gap-1">
                      <div className="h-1 w-1 rounded-full bg-gray-400"></div> Sync Paused
                    </div>
                  )}
                </div>
              ))}
              {jobs.length === 0 && (
                <div className="text-center py-16 px-6 bg-[var(--tg-theme-secondary-bg-color)] rounded-[2rem] opacity-50 border-2 border-dashed border-[var(--tg-theme-hint-color)]">
                  <Shield size={48} className="mx-auto mb-4 opacity-10" />
                  <p className="text-sm font-bold">Safe Deposit Box Empty</p>
                  <p className="text-xs mt-1">Tap the plus to start securing your data.</p>
                </div>
              )}
            </div>

            {status && status.backup.status !== 'idle' && status.backup.status !== 'Success' && (
              <div className="fixed bottom-24 left-6 right-6 bg-blue-600 text-white p-4 rounded-2xl shadow-2xl flex items-center gap-4 animate-in slide-in-from-bottom-8 duration-500 z-50">
                <div className="bg-white/20 p-2 rounded-lg">
                  <RefreshCw size={20} className="animate-spin" />
                </div>
                <div className="text-xs flex-1">
                  <p className="font-black uppercase tracking-wider">Cloud Synchronization</p>
                  <p className="opacity-90 font-medium">{status.backup.current_task}: {status.backup.task_progress}%</p>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'settings' && (
          <div className="space-y-4">
             <div className="bg-orange-500/10 p-4 rounded-2xl border border-orange-500/20 text-orange-700 text-[11px] leading-relaxed">
              <strong className="block mb-1">🔐 Zero-Knowledge Encryption</strong>
              Your files are compressed and encrypted locally using AES-256 before upload. Telegram only sees encrypted blobs. If you lose your password, your backups are gone forever.
            </div>
            <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl space-y-2 shadow-sm">
               <div className="flex justify-between items-center py-3 border-b border-[var(--tg-theme-bg-color)]">
                 <span className="text-sm font-medium">Auto-Compress</span>
                 <div className="h-5 w-10 bg-green-500 rounded-full relative"><div className="absolute right-1 top-1 h-3 w-3 bg-white rounded-full"></div></div>
               </div>
               <button className="w-full flex justify-between items-center py-3 border-b border-[var(--tg-theme-bg-color)]">
                 <span className="text-sm font-medium">App Version</span>
                 <span className="text-xs opacity-50">1.2.5 PRO</span>
               </button>
               <button className="w-full flex justify-between items-center py-3" onClick={() => WebApp.close()}>
                 <span className="text-sm font-bold text-red-500">Exit Application</span>
               </button>
            </div>
          </div>
        )}
      </main>

      <footer className="mt-12 text-center opacity-30 text-[9px] uppercase tracking-[0.2em] font-bold">
        Secure Cloud Protocol v2
      </footer>
    </div>
  );
}

export default App;
