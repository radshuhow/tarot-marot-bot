module.exports={apps:['api','bot','worker'].map(name=>({
 name:'arcana-'+name,cwd:__dirname,script:'.venv/bin/python',interpreter:'none',
 args:name==='api'?'-m uvicorn api:app --host 127.0.0.1 --port 8000':name+'.py',
 instances:1,autorestart:true,exp_backoff_restart_delay:1000,kill_timeout:30000
}))}
