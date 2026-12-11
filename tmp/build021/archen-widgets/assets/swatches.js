(function($){
  function sync($form){
    $form.find('.archen-sw').each(function(){
      var $sw=$(this),name=$sw.data('attribute'),$sel=$form.find('select[name="'+name+'"]'),val=$sel.val()||'';
      var avail={};$sel.find('option').each(function(){if(this.value)avail[this.value]=!this.disabled;});
      $sw.find('.archen-sw__b').each(function(){var v=$(this).data('value')+'';
        var off=!(v in avail)||avail[v]===false;
        $(this).attr('aria-checked',v===val?'true':'false').toggleClass('is-off',off).attr('aria-disabled',off?'true':'false');});
      var cur=$sw.find('[aria-checked="true"]').attr('title')||'';
      $form.find('.archen-sw-cur[data-for="'+name+'"]').text(cur);
    });
  }
  $(document).on('click','.archen-sw__b',function(){
    var $b=$(this),$form=$b.closest('form.variations_form'),$sel=$form.find('select[name="'+$b.closest('.archen-sw').data('attribute')+'"]');
    var v=$b.data('value')+'';
    if($b.hasClass('is-off')){
      // Not combinable with the current choice: start over from this option
      $form.find('.variations select').not($sel).val('');
      $sel.val(v).trigger('change');
      setTimeout(function(){
        $form.find('.variations select').not($sel).each(function(){
          var $s=$(this);if($s.val())return;
          var first=$s.find('option').filter(function(){return this.value&&!this.disabled;}).first().val();
          if(first){$s.val(first).trigger('change');}
        });
      },30);
      return;
    }
    $sel.val($sel.val()===v?'':v).trigger('change');
  });
  $(document).on('woocommerce_update_variation_values reset_data','form.variations_form',function(){sync($(this));});
  $(document).on('wc_variation_form','form.variations_form',function(){
    var $f=$(this);
    $f.find('.archen-sw').each(function(){var name=$(this).data('attribute');
      var $lab=$(this).closest('tr').find('th.label label, .label label').first();
      if($lab.length&&!$lab.find('.archen-sw-cur').length){$lab.append(' <span class="archen-sw-cur" data-for="'+name+'"></span>');}});
    sync($f);});
  // Fallback when a combination has no own photo
  $(document).on('found_variation','form.variations_form',function(e,v){
    var $g=$('.woocommerce-product-gallery').first();$g.find('.archen-nophoto').remove();
    var base=(window.archenSw&&archenSw.baseImage)||0;
    if(!v.image_id||+v.image_id===+base){$g.append($('<div class="archen-nophoto" aria-live="polite">').text(archenSw.noPhoto));}
  });
  $(document).on('reset_data','form.variations_form',function(){$('.archen-nophoto').remove();});
})(jQuery);
