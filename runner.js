self.onmessage=async()=>{
 try{
  importScripts('https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.js');
  const pyodide=await loadPyodide({stdout:(s)=>self.postMessage({type:'out',text:s}),stderr:(s)=>self.postMessage({type:'out',text:s})});
  const response=await fetch('./flowers.py');
  if(!response.ok) throw new Error('Could not load flowers.py');
  let source=await response.text();
  source=source.replace('def supports_ansi():','def supports_ansi():\n    return True\n\ndef _original_supports_ansi():');
  source=source.replace('    size = shutil.get_terminal_size((110, 44))','    size = os.terminal_size((100, 40))');
  self.postMessage({type:'ready'});
  await pyodide.runPythonAsync(source,{globals:pyodide.toPy({__name__:'__main__'})});
 }catch(err){self.postMessage({type:'error',message:String(err)})}
};
