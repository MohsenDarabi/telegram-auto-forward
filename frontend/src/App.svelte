<script>
  import { onMount } from 'svelte';
  import axios from 'axios';

  const pollIntervalMs = 1500;

  let status = null;
  let jobs = [];
  let activeTab = 'backup';
  let showAddJob = false;
  let newJob = { name: '', local_path: '', channel_id: '', password: '', is_active: true };
  let isAdding = false;
  let backendError = null;
  let forwarderForm = { source: '', dest: '', start_id: 0 };

  const formatBytes = (bytes) => {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${(bytes / Math.pow(k, i)).toFixed(2)} ${sizes[i]}`;
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return 'Never';
    const date = new Date(dateStr);
    return date.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE || '/api',
  });

  const fetchData = async () => {
    try {
      const [statusRes, jobsRes] = await Promise.all([
        api.get('/status'),
        api.get('/backup/jobs'),
      ]);
      status = statusRes.data;
      jobs = jobsRes.data;
      backendError = null;
    } catch (e) {
      backendError = 'Backend unreachable. Check if the API is running.';
      console.error('Connection error', e);
    }
  };

  const addJob = async () => {
    if (!newJob.name || !newJob.local_path || !newJob.channel_id || !newJob.password) {
      alert('Please fill in all fields');
      return;
    }
    isAdding = true;
    try {
      await api.post('/backup/jobs', newJob);
      newJob = { name: '', local_path: '', channel_id: '', password: '', is_active: true };
      showAddJob = false;
      await fetchData();
    } catch (e) {
      alert(`Error: ${e.response?.data?.detail || e.message}`);
    } finally {
      isAdding = false;
    }
  };

  const deleteJob = async (id) => {
    if (confirm('Delete this backup?')) {
      await api.delete(`/backup/jobs/${id}`);
      await fetchData();
    }
  };

  const toggleJob = async (id) => {
    await api.post(`/backup/jobs/${id}/toggle`);
    await fetchData();
  };

  const startSync = async (id) => {
    await api.post(`/backup/jobs/${id}/scan-now`);
    await fetchData();
  };

  const stopSync = async () => {
    await api.post('/backup/jobs/stop');
    await fetchData();
  };

  const startForwarder = async () => {
    await api.post('/forwarder/start', null, {
      params: {
        source: forwarderForm.source || undefined,
        dest: forwarderForm.dest || undefined,
        start_id: forwarderForm.start_id || 0,
      },
    });
  };

  const stopForwarder = async () => {
    await api.post('/forwarder/stop');
  };

  onMount(() => {
    fetchData();
    const interval = setInterval(fetchData, pollIntervalMs);
    return () => clearInterval(interval);
  });

  $: isAnyJobRunning = status?.backup && status.backup.status !== 'idle';
</script>

<div class="page">
  {#if backendError}
    <div class="banner error">{backendError}</div>
  {/if}

  <header class="header">
    <div>
      <div class="eyebrow">Telegram Cloud Agent</div>
      <h1>Backup + Forwarding Console</h1>
    </div>
    <div class={`pill ${status?.is_connected ? 'ok' : 'bad'}`}>
      {status?.is_connected ? 'CONNECTED' : 'OFFLINE'}
    </div>
  </header>

  <nav class="tabs">
    <button class:active={activeTab === 'backup'} on:click={() => (activeTab = 'backup')}>Backup</button>
    <button class:active={activeTab === 'forwarder'} on:click={() => (activeTab = 'forwarder')}>Forwarder</button>
    <button class:active={activeTab === 'system'} on:click={() => (activeTab = 'system')}>System</button>
  </nav>

  {#if activeTab === 'backup'}
    <section class="section">
      <div class="section-head">
        <h2>Backup Channels</h2>
        <button class="primary" on:click={() => (showAddJob = !showAddJob)}>
          {showAddJob ? 'Close' : 'Add Channel'}
        </button>
      </div>

      {#if showAddJob}
        <div class="card form">
          <input placeholder="Device Name" bind:value={newJob.name} />
          <div class="row">
            <input placeholder="Local Path (/Users/...)" bind:value={newJob.local_path} />
            <button class="primary" on:click={async () => {
              try {
                const res = await api.post('/backup/pick-folder');
                newJob = { ...newJob, local_path: res.data.path };
              } catch (e) {
                alert(`Picker error: ${e.response?.data?.detail || e.message}`);
              }
            }}>Pick</button>
          </div>
          <input placeholder="Telegram Channel Link" bind:value={newJob.channel_id} />
          <input type="password" placeholder="Encryption Password" bind:value={newJob.password} />
          <button class="primary wide" disabled={isAdding} on:click={addJob}>
            {isAdding ? 'Creating...' : 'Register Device'}
          </button>
        </div>
      {/if}

      <div class="grid">
        {#if jobs.length === 0}
          <div class="card empty">No backup jobs yet.</div>
        {/if}

        {#each jobs as job}
          <div class="card job">
            <div class="row">
              <div class="job-title">
                <h3>{job.name}</h3>
                {#if job.is_active}<span class="dot"></span>{/if}
              </div>
              <div class="actions">
        <button class={`toggle ${job.is_active ? 'on' : ''}`} on:click={() => toggleJob(job.id)} aria-label="Toggle job active state"></button>
        <button class="danger" on:click={() => deleteJob(job.id)} aria-label="Delete job">Delete</button>
              </div>
            </div>
            <div class="meta mono">{job.local_path}</div>
            <div class="meta mono">{job.channel_id}</div>

            <div class="stats">
              <div>
                <div class="label">Total Space</div>
                <div class="value">{formatBytes(job.total_size_bytes || 0)}</div>
              </div>
              <div>
                <div class="label">Last Sync</div>
                <div class="value">{formatDate(job.last_successful_backup)}</div>
              </div>
            </div>

            <div class="row">
              {#if status?.backup?.active_job_id === job.id && status?.backup?.status !== 'idle'}
                <button class="danger wide" on:click={stopSync}>Stop Sync</button>
              {:else}
                <button class="primary wide" on:click={() => startSync(job.id)}>Start Full Sync</button>
              {/if}
            </div>
          </div>
        {/each}
      </div>
    </section>
  {/if}

  {#if activeTab === 'forwarder'}
    <section class="section">
      <div class="card">
        <h2>Channel Forwarder</h2>
        <div class="form">
          <input placeholder="Source Channel (t.me/...)" bind:value={forwarderForm.source} />
          <input placeholder="Destination Channel (t.me/...)" bind:value={forwarderForm.dest} />
          <input type="number" placeholder="Start ID (optional)" bind:value={forwarderForm.start_id} />
        </div>

        <div class="status">
          <div class="status-row">
            <span>Progress</span>
            <span>{status?.forwarder?.current || 0} / {status?.forwarder?.total || 0}</span>
          </div>
          <div class="progress">
            <div
              class="bar"
              style={`width: ${
                status?.forwarder?.total
                  ? Math.min(100, Math.round((status.forwarder.current / status.forwarder.total) * 100))
                  : 0
              }%`}
            ></div>
          </div>
          <div class="status-row">
            <span>Status</span>
            <span class="mono">{status?.forwarder?.status || 'idle'}</span>
          </div>
          {#if status?.forwarder?.last_error}
            <div class="error-text mono">{status.forwarder.last_error}</div>
          {/if}
        </div>

        <div class="row">
          <button class="primary wide" on:click={startForwarder}>Start Forwarding</button>
          <button class="danger wide" on:click={stopForwarder}>Stop</button>
        </div>
      </div>
    </section>
  {/if}

  {#if activeTab === 'system'}
    <section class="section">
      <div class="card">
        <h2>System Activity</h2>
        <div class="status">
          <div class="status-row">
            <span>Current Task</span>
            <span class="mono">{status?.backup?.current_task || 'idle'}</span>
          </div>
          <div class="status-row">
            <span>Current File</span>
            <span class="mono">{status?.backup?.current_file || '-'}</span>
          </div>
          <div class="progress">
            <div class="bar" style={`width: ${status?.backup?.task_progress || 0}%`}></div>
          </div>
          <div class="status-row">
            <span>Progress</span>
            <span>{status?.backup?.task_progress || 0}%</span>
          </div>
          <div class="status-row">
            <span>Bytes</span>
            <span>{formatBytes(status?.backup?.task_current_bytes || 0)} / {formatBytes(status?.backup?.task_total_bytes || 0)}</span>
          </div>
          <div class="status-row">
            <span>Status</span>
            <span class="mono">{status?.backup?.status || 'idle'}</span>
          </div>
          {#if status?.backup?.last_error}
            <div class="error-text mono">{status.backup.last_error}</div>
          {/if}
        </div>
      </div>
    </section>
  {/if}

  {#if isAnyJobRunning}
    <div class="toast">
      <div>
        <div class="eyebrow">Active</div>
        <div class="mono">{status?.backup?.current_task}</div>
      </div>
      <button class="ghost" on:click={stopSync}>Stop</button>
    </div>
  {/if}
</div>
