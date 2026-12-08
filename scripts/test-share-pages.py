import importlib.util, unittest, subprocess, json
spec=importlib.util.spec_from_file_location('share',__file__.replace('test-share-pages','share-pages'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ShareTests(unittest.TestCase):
 def test_browser_server_keys_agree(self):
  value='2026-12-08/am/한국 뉴스'
  actual=subprocess.check_output(['node','--experimental-strip-types','--input-type=module','-e',f'import {{shareKey}} from "./lib/share.ts";console.log(shareKey({json.dumps(value)}))'],text=True).strip()
  self.assertEqual(m.key(value),actual)
 def test_numeric_identity(self):
  self.assertEqual(m.slug('aagag-698759-0'),'698759')
  self.assertEqual(m.slug('aagag-698759',True),'c698759')
 def test_html_escaping(self):
  html=m.render('\"><script>alert(1)</script>','a & b','https://example.com/a.jpg','https://example.com','/daily-k/?story=1')
  self.assertNotIn('<script>alert(1)',html)
  self.assertIn('a &amp; b',html)
 def test_image_selection(self):
  self.assertEqual(m.image({'imageUrl':'javascript:alert(1)','bodyImages':[{'url':'https://example.com/p.jpg'}]}),'https://example.com/p.jpg')
 def test_generated_links(self):
  pages=m.generate()
  self.assertGreater(len(pages),100)
  self.assertTrue(all('og:title' in p and 'og:image' in p and 'og:description' in p for p in pages.values()))
if __name__=='__main__':unittest.main()
