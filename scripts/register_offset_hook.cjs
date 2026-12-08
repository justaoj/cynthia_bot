'use strict';
// Select our offset fixture without changing the frozen original benchmark.
const original=require.resolve('./paired_server_hook.cjs');
require.cache[original]={id:original,filename:original,loaded:true,exports:require('./paired_server_hook_offset.cjs')};
