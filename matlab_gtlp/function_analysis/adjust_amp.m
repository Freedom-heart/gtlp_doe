function amp_gt = adjust_amp(x,z,gt_model,index)
%通过逆向GT调整并得到幅度amp
% x,z：输入数据
% gt_fun：graytable model结构体
%  index: [ind_min;ind_max]包含两行，指定各峰值/谷值的位置
gt_fun = gt_load(gt_model);
z_gt = gt_fun(z);
ind_min = index(1,:);
ind_max = index(2,:);
figure('Position',[100 100 300 140])
plot(x,z_gt),hold on
plot(x,z,'--')
plot(x(ind_max),z_gt(ind_max),'*r')
plot(x(ind_min),z_gt(ind_min),'*k')
x_mean = (x(ind_max)+x(ind_min))/2;
z_mean = (z_gt(ind_max)+z_gt(ind_min))/2;
plot(x_mean,z_mean,'-o')
for jj=1:length(ind_max)
    amp_gt(jj) = z_gt(ind_max(jj))-z_gt(ind_min(jj));
end
plot(x_mean,amp_gt,'-o')
grid on,grid minor,axis tight
line(xlim,255/2*[1,1],'LineStyle','--')
title('amp. after GT^{-1}')
ylim([0,255])
xlabel('x pos')
ylabel('Dose_{GT}')
end

