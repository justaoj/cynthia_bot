'use strict';
const original=require.resolve('./paired_server_hook.cjs');
require.cache[original]={id:original,filename:original,loaded:true,exports:require('./timer_audit_hook.cjs')};
