import { useEffect, useState } from 'react';
import WebApp from '@twa-dev/sdk';
import axios from 'axios';
import { Shield, Forward, Settings, RefreshCw, Folder } from 'lucide-react';

interface Status {
  forwarder: { current: number; total: number; status: string };
  backup: { current_file: string; status: string; uploaded: number };
  is_connected: boolean;
}

function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [activeTab, setActiveTab] = useState<'forwarder' | 'backup' | 'settings'>('forwarder');

  useEffect(() => {
    WebApp.ready();
    WebApp.expand();
    
    // Polling status
    const interval = setInterval(async () => {
      try {
        const res = await axios.get('/api/status');
        setStatus(res.data);
      } catch (e) {
        console.error("Failed to fetch status", e);
      }
    }, 2000);

    return () => clearInterval(interval);
  }, []);

  const startForwarding = async () => {
    await axios.post('/api/forwarder/start');
    WebApp.HapticFeedback.notificationOccurred('success');
  };

  const stopForwarding = async () => {
    await axios.post('/api/forwarder/stop');
    WebApp.HapticFeedback.impactOccurred('medium');
  };

  return (
    <div className="min-h-screen bg-[var(--tg-theme-bg-color)] text-[var(--tg-theme-text-color)] font-sans p-4">
      <header className="flex justify-between items-center mb-6">
        <h1 className="text-xl font-bold">Forwarder Cloud</h1>
        <div className={`h-3 w-3 rounded-full ${status?.is_connected ? 'bg-green-500' : 'bg-red-500'}`}></div>
      </header>

      {/* Tabs */}
      <div className="flex bg-[var(--tg-theme-secondary-bg-color)] p-1 rounded-xl mb-6">
        <button 
          onClick={() => setActiveTab('forwarder')}
          className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'forwarder' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}
        >
          <Forward size={20} />
          <span className="text-[10px] mt-1">Forwarder</span>
        </button>
        <button 
          onClick={() => setActiveTab('backup')}
          className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'backup' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}
        >
          <Shield size={20} />
          <span className="text-[10px] mt-1">Backup</span>
        </button>
        <button 
          onClick={() => setActiveTab('settings')}
          className={`flex-1 flex flex-col items-center py-2 rounded-lg transition ${activeTab === 'settings' ? 'bg-[var(--tg-theme-button-color)] text-[var(--tg-theme-button-text-color)]' : ''}`}
        >
          <Settings size={20} />
          <span className="text-[10px] mt-1">Settings</span>
        </button>
      </div>

      {/* Content */}
      <main className="space-y-4">
        {activeTab === 'forwarder' && (
          <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl shadow-sm">
            <h2 className="font-semibold mb-4 flex items-center gap-2">
              <Forward size={18} className="text-blue-500" /> Channel Forwarder
            </h2>
            
            <div className="space-y-3">
              <div className="flex justify-between text-sm opacity-70">
                <span>Status</span>
                <span className="capitalize">{status?.forwarder.status || 'Idle'}</span>
              </div>
              
              {status?.forwarder.status === 'running' && (
                <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
                  <div 
                    className="bg-blue-500 h-full transition-all duration-500" 
                    style={{ width: `${(status.forwarder.current / status.forwarder.total) * 100}%` }}
                  ></div>
                </div>
              )}
              
              <div className="flex gap-2 pt-2">
                <button 
                  onClick={startForwarding}
                  disabled={status?.forwarder.status === 'running'}
                  className="flex-1 bg-blue-500 text-white py-3 rounded-xl font-medium disabled:opacity-50"
                >
                  Start
                </button>
                <button 
                  onClick={stopForwarding}
                  className="flex-1 bg-red-500 text-white py-3 rounded-xl font-medium"
                >
                  Stop
                </button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'backup' && (
          <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl shadow-sm">
            <h2 className="font-semibold mb-4 flex items-center gap-2">
              <Shield size={18} className="text-green-500" /> Cloud Backup
            </h2>
            
            <div className="space-y-4">
              <div className="p-3 bg-[var(--tg-theme-bg-color)] rounded-xl border border-[var(--tg-theme-hint-color)] opacity-50">
                <div className="flex items-center gap-3 text-sm">
                  <Folder size={20} />
                  <div className="truncate">
                    <p className="font-medium">Watching Folder</p>
                    <p className="text-[10px]">~/Library/MobileSync/Backup</p>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex justify-between text-sm opacity-70">
                  <span>Current File</span>
                  <span className="truncate max-w-[150px]">{status?.backup.current_file || 'None'}</span>
                </div>
                <div className="flex justify-between text-sm opacity-70">
                  <span>Status</span>
                  <span className="capitalize">{status?.backup.status}</span>
                </div>
              </div>

              <button className="w-full bg-green-600 text-white py-3 rounded-xl font-medium flex items-center justify-center gap-2">
                <RefreshCw size={18} /> Sync Now
              </button>
            </div>
          </div>
        )}

        {activeTab === 'settings' && (
          <div className="space-y-4">
            <div className="bg-[var(--tg-theme-secondary-bg-color)] p-4 rounded-2xl">
              <p className="text-sm opacity-70 mb-4">Manage your encryption and paths.</p>
              <button className="w-full text-left py-3 border-b border-gray-100 flex justify-between items-center">
                <span>Encryption Key</span>
                <span className="text-blue-500 text-sm">Update</span>
              </button>
              <button className="w-full text-left py-3 border-b border-gray-100 flex justify-between items-center">
                <span>Watch Folders</span>
                <span className="text-blue-500 text-sm">Edit</span>
              </button>
            </div>
          </div>
        )}
      </main>

      <footer className="mt-8 text-center opacity-40 text-xs">
        <p>Telegram Secure Cloud v1.0.0</p>
      </footer>
    </div>
  );
}

export default App;
