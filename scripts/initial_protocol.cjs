// Original presentation compatibility: swap only the two initial lead announcements.
'use strict';
function opponentFirst(message,channel){
 const lines=message.split('\n');
 if(!lines.includes('|start')||!lines.includes('|turn|1')||![1,2].includes(channel))return message;
 const own=lines.findIndex(x=>x.startsWith(`|switch|p${channel}a:`));
 const other=lines.findIndex(x=>x.startsWith(`|switch|p${3-channel}a:`));
 if(own>=0&&other>=0&&own<other)[lines[own],lines[other]]=[lines[other],lines[own]];
 return lines.join('\n');
}
module.exports={opponentFirst};
