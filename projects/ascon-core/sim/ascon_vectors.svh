// ascon_vectors.svh - SINH BỞI gen_vectors.py (KAT copy), không sửa tay.
// run_vector(tên, key, nonce, AD, CT, tag, PT mong đợi, auth mong đợi): byte dạng chuỗi hex.
localparam int N_VECTORS = 11;
task automatic run_all_vectors();
  // kat1: PT 0, AD 0
  run_vector("kat1", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "",
             "",
             "4f9c278211bec9316bf68f46ee8b2ec6", "", 1'b1);
  // kat6: PT 0, AD 5 (partial)
  run_vector("kat6", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "3031323334",
             "",
             "f7cc167f8fed3aeea99b385b8622157e", "", 1'b1);
  // kat17: PT 0, AD 16 (exact rate)
  run_vector("kat17", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f",
             "",
             "e4230cdb8330ee9dc0cfd7c7b346e6dc", "", 1'b1);
  // kat265: PT 8, AD 0 (no AD)
  run_vector("kat265", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "",
             "e8c3deee246cc5ea",
             "e455ef6b33b782a3dd91ed6695373c27", "2021222324252627", 1'b1);
  // kat101: PT 3, AD 1
  run_vector("kat101", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "30",
             "96107d",
             "d3e1076a5e5666c5341e929ff172806d", "202122", 1'b1);
  // kat545: PT 16, AD 16 (both exact rate)
  run_vector("kat545", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f",
             "6373ebb28be97c9bac090cf399c13ef1",
             "3abfc0d209e8f4844c90814d13f32c59", "202122232425262728292a2b2c2d2e2f", 1'b1);
  // kat792: PT 23, AD 32 (2 AD blocks, odd PT)
  run_vector("kat792", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f404142434445464748494a4b4c4d4e4f",
             "cb34d04660a66dbfbe9c856601f5b8aa51a499b55ac8f7",
             "8eb14253c9efa3d5065c50bdf1803947", "202122232425262728292a2b2c2d2e2f30313233343536", 1'b1);
  // kat1074: PT 32, AD 17 (2 MSG blocks exact, AD over a block)
  run_vector("kat1074", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f40",
             "bf77c71b3de9f1c5b372ef273a08e89be9675adc5777342f1d1ef3c5d4bfc7aa",
             "055dd1908bb4c524bc967452ffdaa943", "202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f", 1'b1);
  // tb_orig: old testbench vector
  run_vector("tb_orig", "000102030405060708090a0b0c0d0e0f", "000102030405060708090a0b0c0d0e0f",
             "4142434445464748",
             "2fde0a684fa6030f",
             "362d892e8602f831fde88d49ddd7bfdc", "1122334455667788", 1'b1);
  // kat792_badtag: wrong tag (last word)
  run_vector("kat792_badtag", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f404142434445464748494a4b4c4d4e4f",
             "cb34d04660a66dbfbe9c856601f5b8aa51a499b55ac8f7",
             "8eb14253c9efa3d5065c50bdf18039c7", "202122232425262728292a2b2c2d2e2f30313233343536", 1'b0);
  // kat545_badtag: wrong tag (first word)
  run_vector("kat545_badtag", "000102030405060708090a0b0c0d0e0f", "101112131415161718191a1b1c1d1e1f",
             "303132333435363738393a3b3c3d3e3f",
             "6373ebb28be97c9bac090cf399c13ef1",
             "3bbfc0d209e8f4844c90814d13f32c59", "202122232425262728292a2b2c2d2e2f", 1'b0);
endtask
