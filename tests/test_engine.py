import hashlib
import io
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import engine

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.events=[]; self.e=engine.Engine(self.temp.name,lambda k,v:self.events.append((k,v)))
        self.url='https://www.youtube.com/watch?v=abcdefghijk'
    def test_links(self):
        for url in (self.url,'https://youtu.be/abcdefghijk','https://youtube.com/shorts/abcdefghijk','https://music.youtube.com/watch?v=abc'):
            self.assertEqual(engine.validate_url(url),url)
        for url in ('https://youtube.com.evil.test/watch?v=x','https://youtube.com/playlist?list=xyz','--exec evil','https://user@youtube.com/watch?v=x','https://youtube.com:123/watch?v=x','https://youtu.be/a b'):
            with self.assertRaises(ValueError): engine.validate_url(url)
    def test_targets(self):
        self.assertEqual(engine.target('Darwin','arm64')[2],'darwin-arm64')
        self.assertEqual(engine.target('Darwin','x86_64')[2],'darwin-x64')
        self.assertEqual(engine.target('Windows','AMD64')[0],'yt-dlp.exe')
    def test_mp3_command(self):
        a=self.e.command(self.url,self.temp.name,'MP3','320')
        self.assertEqual(a[-2:],['--',self.url]); self.assertIn('320K',a); self.assertIn('--no-playlist',a); self.assertIn('--no-simulate',a)
        self.assertIn('deno:'+str(self.e.deno),a)
    def test_mp4_command(self):
        a=self.e.command(self.url,self.temp.name,'MP4','2160')
        self.assertIn('bv*[height<=2160]+ba/b[height<=2160]',a); self.assertIn('--recode-video',a); self.assertIn('mp4',a)
        with self.assertRaises(ValueError): self.e.command(self.url,self.temp.name,'MP4','999')
    def test_hash(self):
        h='a'*64; self.assertEqual(engine.sha_from(h+' *yt-dlp.exe','yt-dlp.exe'),h)
        with self.assertRaises(RuntimeError): engine.sha_from(h+' other','yt-dlp.exe')
    def test_fetch(self):
        class Response(io.BytesIO):
            headers={'Content-Length':'3'}
        dest=Path(self.temp.name)/'test'
        with patch('engine.urlopen',return_value=Response(b'abc')):
            engine.fetch('https://example.test',dest,hashlib.sha256(b'abc').hexdigest(),lambda _:None,threading.Event())
        self.assertEqual(dest.read_bytes(),b'abc')
        with patch('engine.urlopen',return_value=Response(b'abc')):
            with self.assertRaises(RuntimeError): engine.fetch('https://example.test',dest,'0'*64,lambda _:None,threading.Event())
    def test_update_fallback(self):
        with patch.object(self.e,'ensure'),patch.object(self.e,'run',return_value=(1,['ERROR: offline'])),patch.object(self.e,'version',return_value='old'):
            self.assertEqual(self.e.update(True),'old'); self.assertTrue(any(k=='warning' for k,v in self.events))
    def test_update_throttle(self):
        with patch.object(self.e,'ensure'),patch.object(self.e,'run',return_value=(0,['Updated'] )) as run,patch.object(self.e,'version',return_value='new'):
            self.assertEqual(self.e.update(True),'new'); self.assertEqual(self.e.update(),'new'); self.assertEqual(run.call_count,1)
    def test_download_simulation(self):
        dest=Path(self.temp.name)/'sample.mp3'; dest.write_bytes(b'fake')
        def fake_run(cmd,callback):
            callback('MDPROGRESS: 42.5%'); callback('MDOUTPUT:'+str(dest)); return 0,[]
        with patch.object(self.e,'update',return_value='new'),patch.object(self.e,'run',side_effect=fake_run):
            self.assertEqual(self.e.download(self.url,self.temp.name,'MP3','320'),dest)
        self.assertIn(('progress',42.5),self.events)
    def test_download_missing_output(self):
        with patch.object(self.e,'update',return_value='new'),patch.object(self.e,'run',return_value=(0,[])):
            with self.assertRaises(RuntimeError): self.e.download(self.url,self.temp.name,'MP3','320')
    def test_subprocess(self):
        import sys
        rc,lines=self.e.run([sys.executable,'-c','print("test")']); self.assertEqual((rc,lines),(0,['test']))
        self.e.cancel()
        with self.assertRaises(engine.Cancelled): self.e.run([sys.executable,'-V'])

if __name__=='__main__': unittest.main()
