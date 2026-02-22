import { useEffect, useState } from 'react';
import WebApp from '@twa-dev/sdk';
import axios from 'axios';
import { Forward, RefreshCw, Plus, Trash2, FileArchive, Square, Play } from 'lucide-react';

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
    task_progress: number;
    task_current_bytes: number;
    task_total_bytes: number;
    active_job_id?: number;
  };
  is_connected: boolean;
}

const formatBytes = (bytes: number) => {
  if (!bytes || bytes === 0) return '0 B';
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
  const [activeTab, setActiveTab] = useState<'forwarder' | 'backup' | 'settings'>('backup');
  const [showAddJob, setShowAddJob] = useState(false);
  const [newJob, setNewJob] = useState<BackupJob>({
    name: '', local_path: '', channel_id: '', password: '', is_active: true
  });
  const [isAdding, setIsAdding] = useState(false);

  useEffect(() => {
    WebApp.ready();
    WebApp.expand();
    
    const interval = setInterval(fetchData, 1500);
    fetchData();
    return () => clearInterval(interval);
  }, []);

  const fetchData = async () => {
    try {
      const [statusRes, jobsRes] = await Promise.all([
        axios.get('/api/status'),
        axios.get('/api/backup/jobs')
      ]);
      setStatus(statusRes.data);
      setJobs(jobsRes.data);
    } catch (e) {
      console.error("Connection error", e);
    }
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
      fetchData();
      WebApp.HapticFeedback.notificationOccurred('success');
    } catch (e: any) { 
      WebApp.showAlert(`Error: ${e.response?.data?.detail || e.message}`);
    } finally {
      setIsAdding(false);
    }
  };

  const deleteJob = async (id: number) => {
    if (window.confirm("Delete this backup?")) {
      await axios.delete(`/api/backup/jobs/${id}`);
      fetchData();
    }
  };

  const toggleJob = async (id: number) => {
    try {
      WebApp.HapticFeedback.impactOccurred('light');
      await axios.post(`/api/backup/jobs/${id}/toggle`);
      fetchData();
    } catch (e) { console.error(e); }
  };

  const startSync = async (id: number) => {
    try {
      await axios.post(`/api/backup/jobs/${id}/scan-now`);
      WebApp.HapticFeedback.notificationOccurred('success');
    } catch (e: any) {
      WebApp.showAlert(`Failed: ${e.message}`);
    }
  };

  const stopSync = async () => {
    try {
      await axios.post('/api/backup/jobs/stop');
      WebApp.HapticFeedback.impactOccurred('medium');
    } catch (e) { console.error(e); }
  };

  const isAnyJobRunning = status?.backup && status.backup.status !== 'idle';

  return (
    <div className="min-h-screen bg-[var(--tg-theme-bg-color)] text-[var(--tg-theme-text-color)] p-4 pb-32">
      <header className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-black italic tracking-tighter">CLOUD AGENT</h1>
        <div className={`px-2 py-1 rounded-full text-[10px] font-bold ${status?.is_connected ? 'bg-green-500/20 text-green-500' : 'bg-red-500/20 text-red-500'}`}>
          {status?.is_connected ? 'CONNECTED' : 'OFFLINE'}
        </div>
      </header>

      {/* Main Tabs */}
      <div className="flex bg-[var(--tg-theme-secondary-bg-color)] p-1 rounded-2xl mb-8 border border-[var(--tg-theme-hint-color)]/20 shadow-inner">
        {['forwarder', 'backup', 'settings'].map((tab) => (
          <button 
            key={tab}
            onClick={() => setActiveTab(tab as any)}
            className={`flex-1 py-2.5 rounded-xl text-xs font-bold uppercase transition-all ${activeTab === tab ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)] shadow-lg scale-[1.02]' : 'opacity-50'}`}
          >
            {tab}
          </button>
        ))}
      </div>

      <main className="space-y-6">
        {activeTab === 'backup' && (
          <>
            <div className="flex justify-between items-center">
              <h2 className="text-lg font-bold flex items-center gap-2 underline decoration-green-500 decoration-4">Backup Channels</h2>
              <button onClick={() => setShowAddJob(!showAddJob)} className="bg-[var(--tg-theme-button-color)] text-white p-2 rounded-xl"><Plus size={20} /></button>
            </div>

            {showAddJob && (
              <div className="bg-[var(--tg-theme-secondary-bg-color)] p-5 rounded-3xl space-y-4 shadow-xl border border-blue-500/30">
                <input type="text" placeholder="Device Name" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.name} onChange={e => setNewJob({...newJob, name: e.target.value})} />
                <input type="text" placeholder="Local Path (/Users/...)" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.local_path} onChange={e => setNewJob({...newJob, local_path: e.target.value})} />
                <input type="text" placeholder="Telegram Channel Link" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.channel_id} onChange={e => setNewJob({...newJob, channel_id: e.target.value})} />
                <input type="password" placeholder="Encryption Password" className="w-full p-3 rounded-xl bg-[var(--tg-theme-bg-color)] border-none text-sm" value={newJob.password} onChange={e => setNewJob({...newJob, password: e.target.value})} />
                <button onClick={addJob} disabled={isAdding} className="w-full bg-green-600 text-white py-4 rounded-2xl font-black uppercase tracking-widest disabled:opacity-50">
                  {isAdding ? 'Creating...' : 'Register Device'}
                </button>
              </div>
            )}

            <div className="space-y-4">
              {jobs.map(job => (
                <div key={job.id} className={`bg-[var(--tg-theme-secondary-bg-color)] p-5 rounded-[2rem] border-2 transition-all ${job.is_active ? 'border-green-500/30 shadow-md' : 'border-transparent opacity-70'}`}>
                  <div className="flex justify-between items-start mb-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-black text-lg truncate">{job.name}</h3>
                        {job.is_active && <span className="h-2 w-2 rounded-full bg-green-500 animate-pulse"></span>}
                      </div>
                      <p className="text-[10px] opacity-50 truncate font-mono">{job.local_path}</p>
                    </div>
                    <div className="flex gap-2">
                      <button onClick={() => toggleJob(job.id!)} className={`w-12 h-6 rounded-full relative transition-all ${job.is_active ? 'bg-green-500' : 'bg-gray-400'}`}>
                        <div className={`absolute top-1 w-4 h-4 bg-white rounded-full transition-all ${job.is_active ? 'right-1' : 'left-1'}`}></div>
                      </button>
                      <button onClick={() => deleteJob(job.id!)} className="text-red-500 p-1"><Trash2 size={18} /></button>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3 mb-4">
                    <div className="bg-[var(--tg-theme-bg-color)] p-3 rounded-2xl">
                      <p className="text-[9px] uppercase opacity-40 font-bold">Total Space</p>
                      <p className="text-xs font-black text-blue-500">{formatBytes(job.total_size_bytes || 0)}</p>
                    </div>
                    <div className="bg-[var(--tg-theme-bg-color)] p-3 rounded-2xl">
                      <p className="text-[9px] uppercase opacity-40 font-bold">Last Sync</p>
                      <p className="text-xs font-black">{formatDate(job.last_successful_backup)}</p>
                    </div>
                  </div>

                  {/* Sync Actions */}
                  <div className="flex gap-2">
                    {status?.backup && status.backup.active_job_id === job.id && status.backup.status !== 'idle' ? (
                      <button onClick={stopSync} className="flex-1 bg-red-500 text-white py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2">
                        <Square size={14} fill="currentColor" /> STOP SYNC
                      </button>
                    ) : (
                      <button onClick={() => startSync(job.id!)} className="flex-1 bg-[var(--tg-theme-button-color)] text-white py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2">
                        <Play size={14} fill="currentColor" /> START FULL SYNC
                      </button>
                    )}
                  </div>

                  {/* Detailed Progress */}
                  {status && status.backup.active_job_id === job.id && status.backup.status !== 'idle' && (
                    <div className="mt-6 space-y-3 bg-[var(--tg-theme-bg-color)] p-4 rounded-2xl border border-blue-500/20 shadow-inner">
                      <div className="flex justify-between items-center text-[10px]">
                        <span className="font-black text-blue-500 uppercase flex items-center gap-1">
                          {status.backup.current_task === 'Uploading' ? <RefreshCw size={12} className="animate-spin" /> : <FileArchive size={12} />}
                          {status.backup.current_task}
                        </span>
                        <span className="opacity-50 font-mono truncate max-w-[150px]">{status.backup.current_file}</span>
                      </div>
                      
                      <div className="relative h-4 bg-gray-200/50 rounded-full overflow-hidden">
                        <div 
                          className="absolute inset-y-0 left-0 bg-blue-500 transition-all duration-500" 
                          style={{ width: `${status.backup.task_progress}%` }}
                        ></div>
                        <div className="absolute inset-0 flex items-center justify-center text-[9px] font-black text-white mix-blend-difference">
                          {status.backup.task_progress}%
                        </div>
                      </div>

                      <div className="flex justify-between text-[9px] font-bold">
                        <span className="opacity-60">{formatBytes(status.backup.task_current_bytes)} / {formatBytes(status.backup.task_total_bytes)}</span>
                        <span className="text-blue-500">{status.backup.status}</span>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </>
        )}

        {activeTab === 'forwarder' && (
          <div className="bg-[var(--tg-theme-secondary-bg-color)] p-6 rounded-[2.5rem] border border-blue-500/20 shadow-xl text-center">
            <Forward size={48} className="mx-auto mb-4 text-blue-500 opacity-20" />
            <h2 className="text-xl font-black mb-2 italic">CHANNEL FORWARDER</h2>
            <div className="space-y-4">
              <div className="flex justify-between p-3 bg-[var(--tg-theme-bg-color)] rounded-2xl text-xs font-bold">
                <span className="opacity-40">PROGRESS</span>
                <span className="text-blue-500">{status?.forwarder.current} / {status?.forwarder.total}</span>
              </div>
              <div className="flex gap-2">
                <button onClick={() => axios.post('/api/forwarder/start')} className="flex-1 bg-blue-500 text-white py-4 rounded-2xl font-black">START</button>
                <button onClick={() => axios.post('/api/forwarder/stop')} className="flex-1 bg-red-500 text-white py-4 rounded-2xl font-black">STOP</button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'settings' && (
          <div className="space-y-4">
            <div className="bg-orange-500/10 p-5 rounded-3xl border border-orange-500/20">
              <p className="text-xs font-bold text-orange-700 leading-relaxed italic">
                Files are compressed (.zip) and encrypted (AES-256) locally. Telegram acts as a raw data host. Your Mac is the gatekeeper.
              </p>
            </div>
            <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-3xl space-y-4">
              <button className="w-full text-left p-4 bg-[var(--tg-theme-bg-color)] rounded-2xl flex justify-between font-bold text-sm">
                <span>Auto-Zip Logic</span><span className="text-green-500">ENABLED</span>
              </button>
              <button onClick={() => WebApp.close()} className="w-full p-4 bg-red-500/10 text-red-500 rounded-2xl font-black uppercase tracking-widest text-sm">
                Shutdown UI
              </button>
            </div>
          </div>
        )}
      </main>

      {/* Global Status Banner */}
      {isAnyJobRunning && (
        <div className="fixed bottom-6 left-6 right-6 bg-black text-white p-4 rounded-[2rem] shadow-2xl z-50 flex items-center gap-4 animate-in slide-in-from-bottom-10">
          <div className="bg-blue-500 p-2 rounded-xl animate-pulse"><RefreshCw size={20} className="animate-spin" /></div>
          <div className="flex-1 min-w-0">
            <p className="text-[10px] font-black uppercase tracking-widest opacity-60">{status?.backup.status}</p>
            <p className="text-xs font-bold truncate">{status?.backup.current_file}</p>
          </div>
          <button onClick={stopSync} className="bg-white/10 p-2 rounded-xl"><Square size={16} /></button>
        </div>
      )}
    </div>
  );
}

export default App;
