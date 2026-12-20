function [mod_list,lp_list] = get_lp(amp_gt,amp0)
%通过gt校正后的幅度amp以及模板幅度amp0得到lp曲线
%   amp_gt：通过gt校正后的幅度列表
%   amp0：LP图案所用的归一化幅度
levels = [0.5-amp0/2, 0.5+amp0/2]*255;
mod_list = amp_gt/diff(levels);
lp_list = 1./mod_list;
figure
yyaxis left
plot(mod_list,'o-')
xlabel('Wave #')
ylabel('MTF')
yyaxis right
plot(lp_list,'o-')
ylabel('LP factor')
title('图上点击来关闭')
ginput(1)
close
end

